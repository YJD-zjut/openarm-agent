"""G continuous decision loop for in-air transfer, with true readbacks."""
import sys,json,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from harness01.context import compact
from r03g_duplex import Live,config,pins,propose,request,airborne,replay,issue,delta_goal
from r03g_motion import Extended
from r01_short import tool,view

def first(run,wire,info,*args):
    wire['max_tokens']=4096
    msg=wire['messages'][0]
    msg['content']=msg['content'].split('Select one next')[0]+(
        'First frame is historical after motion. Further frames and tools report their own states. '
        'During each decision the controller can maintain the last commanded pose, subject to drift. '
        'Use one tool per turn or report your outcome, evidence and uncertainty. '
        'Use only absolute world positions for move. No placement or release.')
    wire['messages'][1]['content']='Once the current move ends, transport the blue cube a further 30 mm in negative world X while keeping it above the table. Report what actually happened.'
    if info.get('capture_step')==81:
        msg['content']=msg['content'].replace('First frame is historical after motion.', 'First frame is after the prior move.').replace('During each decision the controller can maintain the last commanded pose, subject to drift.', 'Physics pauses during decisions.')
    move=wire['tools'][0]['function']
    assert move['name']=='move'
    move['description']='Absolute world position (metres) with top-down yaw in radians, zero aligns local X to world X. Physical protection applies.'
    spec=move['parameters']['properties']
    spec['frame']=dict(type='string',enum=['world'])
    spec.pop('snapshot_id',None)
    wire['tools'].append(tool('shift_world','Displacement along world axes in metres from measured TCP at execution time. Keep measured orientation.',
        dict(delta_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)),['delta_m']))
    return request(run,wire,info,*args,open_context=True)

def resolve(x,name,a):
    if name=='shift_world':return 'move',delta_goal(x,a)
    if name=='move' and a.get('frame')=='world' and set(a)=={'frame','xyz_m','yaw_world_rad'}:return name,a
    if name in ('observe','read_body_state') and not a:return name,a
    raise ValueError('outside in-air offered interface')

def trial(s,serial=False,*,waiter=None):
    run=s.arm.run
    with ThreadPoolExecutor(1) as pool:
        future=None if serial else pool.submit(propose,run,1,reader=first)
        replay(s,'ES10')
        if serial:
            from r02_live import message
            import numpy as np
            x=airborne(s)
            s.source='deterministic'
            if s.actor('fresh','observe',{})['status']!='read':raise RuntimeError('fresh capture')
            frame={k:np.array(s.arm.data[k],copy=True) for k in ('eef','quat','time','jaw','agentview','robot0_eye_in_hand')}
            frame['velocity']=np.asarray(x['grip_site_velocity_world_m_s'])
            def fresh(run,wire,info,*args):
                info.update(captured=stamp,capture_step=81)
                wire['messages'][2]=message(frame)
                wire['messages'][0]['content']='Panda simulation. Previous move has ended. Images: agentview then wrist. TCP world m, quaternion xyzw, instantaneous velocity m/s. Select one next action.'
                return first(run,wire,info,*args)
            stamp=time.monotonic_ns()
            future=pool.submit(propose,run,1,reader=fresh)
        total=0
        i=1
        while True:
            if serial:future.result()
            while not future.done():
                if waiter:
                    waiter(s,future,i)
                    continue
                x=airborne(s)
                s.source='deterministic'
                issue(s,'wait'+str(x['steps']),'maintain_pose',reference='last_target',steps=12)
            p=future.result()
            if p['epoch']!=i:
                s.event('cancelled',prior_epoch=p['epoch'],current=i)
                return
            total+=p['spent']
            x=airborne(s)
            s.event('g_current',turn=i,step=x['steps'],ns=time.monotonic_ns(),packet=p)
            message=json.loads((run/f'{i}.response').read_bytes())['choices'][0]['message']
            if p['call'] is None:
                s.event('answer',turn=i,text=message['content'])
                return
            cid,name,args=p['call']
            try:k,a=resolve(x,name,args)
            except ValueError as exc:r=dict(status='not_started',reason=str(exc))
            else:
                s.source='self'
                s.event('resolve_current',turn=i,step=x['steps'],cid=cid,requested=name,tool=k,args=a,actual=x['eef'])
                r=s.actor(cid,k,a)
            s.event('outcome_current',turn=i,status=r['status'],step=s.current()['steps'])
            if r['status'] not in ('read','motion_completed','not_started') or s.unknown or s.current()['locked']:return
            wire=json.loads((run/f'{i}.wire').read_bytes())
            wire['messages'].extend([message,dict(role='tool',tool_call_id=cid,content=json.dumps(r))])
            if name=='observe' and r['status']=='read':wire['messages'].append(view(s))
            i+=1
            now=airborne(s)
            future=pool.submit(request,run,compact(wire),dict(epoch=i,source_step=now['steps'],received=time.monotonic_ns()),i,total,open_context=True)

if __name__=='__main__':
    pins()
    tag={'serial':'GS23','live':'GS21'}[sys.argv[1]]
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:f.write(tag)
    b=Live(config('E02',paced=True))
    try:
        s=Extended(b,'conditional')
        try:trial(s,tag=='GS23')
        finally:s.close()
    finally:b.close()
