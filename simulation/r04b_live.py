"""H08/T14, isolated Panda. Optional scoped delegation; no oracle in decision path."""
import sys,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from r04_duplex import Live,Session,pins,config,replay,delta_goal,airborne,wait_boundary,CUE_TASK
from r04a_watch import decode, WATCH, STOP, path
from r04_event import read_live
from r01_short import tool
from r02_live import message,request
from r01_api import vec
from r04b_watchdog import sample,validate,FLAGS

CASES={f'R04S{241+i}':x for i,x in enumerate(
    [(c,m) for j,c in enumerate(FLAGS) for m in (('live','serial') if j%2==0 else ('serial','live'))])}
FEEDBACK={f'R04S{261+i}':CASES[f'R04S{245+i}'] for i in range(4)}
CONTROLS={f'R04S{215+i}':(c,'live') for i,c in enumerate(FLAGS)}
TASK=CUE_TASK.split('Propose one')[0]+'Use the latest signal during transport. If it changes, the destination changes relative to the original lift position. Report uncertainty.'
MOVE=tool('shift_world','Commit a total displacement from the lift. Optionally watch one agentview pixel for any RGB change during the first shift. Changes can be unrelated. A watch requests a new review; early braking depends on backend availability.',
          dict(delta_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3),
               watch_xy=dict(type='array',items=dict(type='integer',minimum=0,maximum=383),minItems=2,maxItems=2)),['delta_m'])
NEXT=tool('shift_world','Change destination to this total world offset from original lift (m). Orientation held.',
          dict(delta_m=MOVE['function']['parameters']['properties']['delta_m']),['delta_m'])
NOW=tool('observe','Get current dual image after any outstanding motion. No motion request.',{},[])
STOP2=tool('cancel_transfer','Withdraw further transfer. Maintain hold; no reversal of executed motion.',{},[])

ABSOLUTE=tool('shift_world','Target TCP world m = lift_tcp + total_offset_from_lift_m. Not relative to current TCP. Orientation held.',
              dict(total_offset_from_lift_m=NEXT['function']['parameters']['properties']['delta_m']),
              ['total_offset_from_lift_m'])

def after_observe(x,boundary,receipt,count):
    status=receipt['status']
    if not (status=='motion_completed' or
            status=='partial' and receipt.get('reason')=='visual_revocation'):
        raise ValueError('no confirmed motion end')
    return dict(lift_tcp=x['eef'],first_motion_status=status,reason=receipt.get('reason'),
                first_return_step=boundary['steps'],after_first=boundary['eef'],
                observe_calls_since_return=count)

def revised(call):
    _,name,args=call
    if name!='shift_world':return decode(call)
    if set(args)!={'total_offset_from_lift_m'}:raise ValueError('reference required')
    return 'shift',vec(args['total_offset_from_lift_m'],3).tolist()

class Trial(Session):
    spec=None
    def prepare_motion(self,name,args,state):
        t,c,n=super().prepare_motion(name,args,state)
        if name=='move' and self.spec is not None:
            validate(self.spec)
            if set(c)!={'xyz','quat'}:raise ValueError('watch scope')
            return dict(t,watch_pixel=self.spec),dict(c,watch_pixel=self.spec),n
        return t,c,n

def ask(run,n,step,prior=None,*,moving=False,file=None,context=None):
    p=file or (run/'0.npz' if step==10 else path(run,step))
    with np.load(p,allow_pickle=False) as a:
        f=dict(a)
        if int(round(float(f['time'])*20))!=step:raise ValueError('sample clock')
        if 'velocity' not in f:f['velocity']=np.zeros(3)
        image=message(f)
    if file or step==10:
        from hashlib import sha256
        src=dict(run=run.name,step=step,file=p.name,evidence='sha256:'+sha256(p.read_bytes()).hexdigest(),
                 received_ns=time.monotonic_ns(),capture_ns=None)
    else:src=read_live(p,run.name)
    if src['step']!=step:raise ValueError('sample identity')
    system=('Panda simulation. Agentview then wrist, 384x384 pixels indexed x right y down from top left. '
            'TCP world m. Velocity m/s (zero placeholder if not sampled). One call or finish in text. '
            'The visual signal may or may not change. Prior displacement m: '+json.dumps(prior)+
            f'. Current image step {step}. ')
    feedback=moving and context and 'first_motion_status' in context
    if feedback:
        system+=('First transfer ended; prior displacement was requested, not measured. '
                 'You requested this observation. Hold continues. The reference is lift_tcp, '
                 'not current eef. You may end in text, observe, cancel or revise. '+json.dumps(context))
    elif not moving:
        system+=('A separate pick runs from step 10 through 81. You may request recorded samples, propose/revise a provisional displacement, '
                 'commit a shift after pick with or without monitoring, cancel, or abstain. Provisional proposals never run. '
                 'A watch compares to the pixel of this image. Hold can drift while you think.')
    else:
        system+=('Shift has started. Image may be historical. The controller may finish or brake during inference. '
                 'If needed observe the latest outcome, revise the total offset, or end. '+json.dumps(context))
    w=dict(model='qwen4',max_tokens=4096,reasoning_effort='low',temperature=0,
           messages=[dict(role='system',content=system),dict(role='user',content=TASK),image],
           tools=[ABSOLUTE if feedback else NEXT,STOP2,NOW] if moving else [MOVE,WATCH,STOP])
    packet=request(run,w,dict(epoch=n,source=src,prior=prior),n,0,open_context=True,engine_room=True)
    call=packet['call']
    if not call:return packet,'abstain',None
    cid,name,args=call
    if moving and name=='observe' and not args:return packet,'observe',None
    if moving and name=='review_at':raise ValueError('stage')
    if name=='shift_world' and set(args)=={'delta_m','watch_xy'} and not moving:
        pix=args['watch_xy']
        validate(dict(pixel=pix,rgb=[0,0,0]))
        spec=dict(pixel=pix,rgb=sample(f['agentview'],pix))
        return packet,'watch',dict(delta=vec(args['delta_m'],3).tolist(),spec=spec)
    kind,arg=revised(call) if feedback else decode(call)
    return packet,kind,arg

def pending(run,first):
    history=[]
    pending=None
    packet,k,a=first
    while True:
        history.append(dict(id=packet['epoch'],action=k,args=a,step=packet['source']['step']))
        if k!='review':return dict(packet=packet,kind=k,args=a,history=history,ready_ns=packet['ready_ns'])
        if a['pending'] is not None:pending=a['pending']
        p=path(run,a['step'])
        while not p.exists():
            if (run/'reader-stop').exists():raise RuntimeError('writer ended')
            time.sleep(.005)
        packet,k,a=ask(run,packet['epoch']+1,a['step'],pending)

def wait(s,f,epoch):
    while not f.done():wait_boundary(s,f,epoch)
    return f.result()

def shift(s,x,cid,d,spec):
    goal=delta_goal(x,dict(delta_m=d))
    if spec is not None and np.linalg.norm(d)>.5:raise ValueError('monitor cannot span multiple dispatches')
    s.spec=spec
    try:r=s.actor(cid,'move',goal)
    finally:s.spec=None
    if r['status']=='partial' and r.get('reason')=='visual_revocation':
        b=r['monitor']['brake']
        s.last_motion=dict(xyz=b['anchor'],quat=b['quat'])
    elif r['status']!='motion_completed':return False
    elif spec is not None:s.last_motion={k:r['resolved'][k] for k in ('xyz','quat')}
    airborne(s)
    return r

def trial(s,mode,control,feedback=False,*,matched_watch=False):
    # R05 controlled comparison: change scheduling only. Identical optional
    # delegated braking on either schedule. R04's original defaults stay fixed.
    if matched_watch and (control or mode not in ('live','serial')):
        raise ValueError('matched watch requires a model schedule')
    run=s.arm.run
    with ThreadPoolExecutor(1) as pool:
        try:
            first=None if control else ask(run,1,10)
            f=pool.submit(pending,run,first) if not control and mode=='live' and not matched_watch else None
            replay(s,'ES10')
            s.event('lift_ready',mode=mode)
            if control:
                # Explicit developer positive/negative controls. Never used by autonomous runs.
                with np.load(path(run,81)) as a:
                    xy=[146,219]
                    spec=dict(pixel=xy,rgb=sample(a['agentview'],xy))
                d=[-.03,0.,0.]
                cid='developer'
                s.source='deterministic'
            else:
                if f is None:f=pool.submit(pending,run,first)
                v=wait(s,f,1)
                s.event('consume_intent',result=v)
                if v['kind'] not in ('shift','watch'):return
                n=v['packet']['epoch']
                cid=v['packet']['call'][0]
                spec=v['args']['spec'] if v['kind']=='watch' else None
                d=v['args']['delta'] if spec else v['args']
                s.source='self'
            x=airborne(s)
            s.event('transport',reference=x,delta=d,spec=spec,backend=mode)
            def reconsider():
                step=x['steps']+2
                while not path(run,step).exists():
                    if (run/'reader-stop').exists():raise RuntimeError('writer ended')
                    time.sleep(.003)
                p,k,a=ask(run,n+1,step,d,moving=True,context=dict(lift_tcp=x['eef']))
                return dict(ready_ns=p['ready_ns'],packet=p,kind=k,args=a)
            background=bool(spec and not control)
            future=pool.submit(reconsider) if background and mode=='live' else None
            receipt=shift(s,x,cid,d,spec if matched_watch or mode=='live' else None)
            if not receipt:return
            observations=0
            boundary=airborne(s)
            s.event('first_return',state=boundary)
            if not control and background and boundary['steps']>=x['steps']+2:
                v=wait(s,future or pool.submit(reconsider),n+1)
                while True:
                    here=airborne(s)
                    s.event('consume_revision',result=v,state=here)
                    packet=v['packet']
                    if v['kind'] in ('cancel','abstain'):break
                    cid=packet['call'][0]
                    s.source='self'
                    if v['kind']=='shift':
                        if not shift(s,x,cid,v['args'],None):return
                        s.event('revised_return',state=airborne(s))
                        break
                    if v['kind']!='observe' or s.actor(cid,'observe',{})['status']!='read':raise ValueError('observe')
                    observations+=1
                    context=(after_observe(x,boundary,receipt,observations) if feedback else
                             dict(lift_tcp=x['eef'],after_first=boundary['eef']))
                    def fresh():
                        p,k,a=ask(run,packet['epoch']+1,here['steps'],d,moving=True,file=filename,
                                  context=context)
                        return dict(ready_ns=p['ready_ns'],packet=p,kind=k,args=a)
                    filename=run/f'{s.arm.i-1}.npz'
                    v=wait(s,pool.submit(fresh),packet['epoch']+1)
            s.source='deterministic'
            r=s.actor('observe_tail','maintain_pose',dict(reference='last_target',steps=12))
            s.event('monitored_tail',status=r['status'],state=s.current())
        finally:(run/'reader-stop').touch(exist_ok=False)

def main(tag):
    condition,mode=(CASES|CONTROLS|FEEDBACK)[tag]
    pins()
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:json.dump([condition,mode],f)
    class Body(Live):
        worker_flags=('--r04-'+condition,)
    b=Body(config('E02',paced=True))
    try:
        s=Trial(b,'conditional')
        try:trial(s,mode,tag in CONTROLS,tag in FEEDBACK)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':main(sys.argv[1])
