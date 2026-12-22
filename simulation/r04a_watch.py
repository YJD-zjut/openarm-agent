"""Read-only evidence requests and revocable post-pick proposals. No actuator here."""
import json
import time
import numpy as np
from r02_live import message, request
from r01_short import tool
from r01_api import vec
from r04_duplex import CUE_TASK, TOOL
from r04_event import read_live

SAMPLES=(15,20,44,59,71,75,81)
WATCH=tool('review_at','Request a recorded dual view at the specified pick step. Optional provisional shift in metres, never dispatched. You may review again.',
           dict(step=dict(type='integer',enum=list(SAMPLES)),pending_m=TOOL['function']['parameters']['properties']['delta_m']),['step'])
STOP=tool('cancel_transfer','Withdraw the pending transfer and request safe hold. Already authorized pick completes independently. No release.',{},[])


def decode(call):
    if call is None:return 'abstain',None
    cid,name,a=call
    if name=='review_at' and set(a) in ({'step'},{'step','pending_m'}):
        if type(a['step'])!=int or a['step'] not in SAMPLES:raise ValueError('unknown sample')
        return 'review',dict(step=a['step'],pending=vec(a['pending_m'],3).tolist() if 'pending_m' in a else None)
    if name=='cancel_transfer' and not a:return 'cancel',None
    if name=='shift_world' and set(a)=={'delta_m'}:return 'shift',vec(a['delta_m'],3).tolist()
    raise ValueError('not offered')


def path(run,step):
    return run/('tap.npz' if step==75 else f'frame-{step}.npz')


def decide(run,turn,step,prior,seen,task=None,*,review_packet=None,engine_room=False,reasoning_effort="low"):
    if step==10:
        src=dict(run=run.name,step=10,capture_ns=None,received_ns=time.monotonic_ns())
        p=run/'0.npz'
    else:
        p=path(run,step)
        until=time.monotonic()+30
        while not p.exists():
            if time.monotonic()>until:raise TimeoutError('missing requested capture')
            time.sleep(.002)
        src=read_live(p,run.name)
        if src['step']!=step:raise ValueError('capture mismatch')
    with np.load(p,allow_pickle=False) as frame:
        image=message(dict(frame,velocity=np.zeros(3) if step==10 else frame['velocity']))
    system=('Panda simulation. Agentview then wrist. TCP world metres, velocity m/s (initial zero placeholder). '
            'Pick runs from step 10 to 81. The visual signal may or may not change. '
            'One action per response. You may request a sample via review_at, optionally propose or revise a pending displacement, '
            'commit shift_world after pick, cancel_transfer or abstain in text. Nothing pending executes by default. '
            'Each requested image replaces the previous view; it may be historical. During inference after lift the controller maintains pose with possible drift. '
            'Cancellation ends pending transfer at safe handoff, not pick or contact protection. '
            f'Current image step {step}. Earlier image steps {seen}. Pending world displacement m: {json.dumps(prior)}.')
    wire=dict(model='qwen4',temperature=0,reasoning_effort=reasoning_effort,max_tokens=4096,
              tools=[TOOL,WATCH,STOP],messages=[dict(role='system',content=system),
              dict(role='user',content=task or CUE_TASK.split('Propose one')[0].strip()),image])
    if review_packet is not None:
        from rua_r05.review_exchange import attach
        wire=attach(run,wire,review_packet,turn,src)
    return request(run,wire,dict(epoch=turn,source=src,prior=prior),turn,0,open_context=True,engine_room=engine_room,allow_none=reasoning_effort=="none")


def respond(run,first,task=None,*,native_read=False,engine_room=False,reasoning_effort="low"):
    """Only recorded evidence and proposals. One consumer, no actuator reference."""
    history=[]
    seen=[]
    current=first
    pending=None
    while True:
        kind,arg=decode(current['call'])
        seen.append(current['source']['step'])
        history.append(dict(epoch=current['epoch'],kind=kind,arg=arg,prior=pending,
                            source_step=seen[-1],ready_ns=current['ready_ns']))
        if kind!='review':
            return dict(ready_ns=current['ready_ns'],packet=current,history=history,
                        disposition=kind,pending=pending)
        if arg['pending'] is not None:pending=arg['pending']
        current=decide(run,current['epoch']+1,arg['step'],pending,seen,task,review_packet=current if native_read else None,engine_room=engine_room,reasoning_effort=reasoning_effort)


def trial(s,mode,task=None,*,native_read=False,engine_room=False,reasoning_effort="low"):
    from concurrent.futures import ThreadPoolExecutor
    from r04_duplex import replay, wait_boundary, airborne, delta_goal
    run=s.arm.run
    first=decide(run,1,10,None,[],task,engine_room=engine_room,reasoning_effort=reasoning_effort)
    s.event('watch_initial',packet=first)
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(respond,run,first,task,native_read=native_read,engine_room=engine_room,reasoning_effort=reasoning_effort) if mode=='live' else None
        replay(s,'ES10')
        boundary=time.monotonic_ns()
        if future is None:future=pool.submit(respond,run,first,task,native_read=native_read,engine_room=engine_room,reasoning_effort=reasoning_effort)
        while not future.done():wait_boundary(s,future,1)
        result=future.result()
    state=airborne(s)
    packet=result['packet']
    for row in result['history']:
        step=row['source_step']
        if step==10:continue
        fresh=read_live(path(run,step),run.name)
        recorded=json.loads((run/f"candidate-{row['epoch']}.json").read_bytes())
        if any(recorded['source'][key]!=fresh[key] for key in ('run','body','step','capture_ns','evidence')):
            raise ValueError('unbound observation')
    s.event('watch_consume',review=result,boundary_ns=boundary,mode=mode,
            step=state['steps'],ns=time.monotonic_ns())
    if result['disposition']=='shift':
        cid,name,args=packet['call']
        goal=delta_goal(state,args)
        s.source='self'
        r=s.actor(cid,'move',goal)
        s.event('watch_outcome',status=r['status'],step=s.current()['steps'],ns=time.monotonic_ns())
        if r['status']!='motion_completed' or s.unknown:return
        airborne(s)
    else:
        s.event('watch_withdrawn',disposition=result['disposition'],issued_shift=False,
                step=state['steps'],ns=time.monotonic_ns())
    s.source='deterministic'
    end=s.actor('observed_tail','maintain_pose',dict(reference='last_target',steps=12))
    s.event('watch_tail',status=end['status'],ns=time.monotonic_ns())


CASES={f'R04S{111+i}':pair for i,pair in enumerate(
       [('cue','live'),('cue','serial'),('other','serial'),('other','live'),('same','live'),('same','serial')])}


AT_LIFT=CUE_TASK.split('Propose one')[0].strip().replace(
    'as the signal.', 'at completion of the lift as the signal. Its earlier colour does not determine the task.')
TIMED={f'R04S{131+i}':pair for i,pair in enumerate(CASES.values())}


def main(tag):
    from pathlib import Path
    from r04_duplex import Live,pins,config,Session
    pins()
    condition,mode=(CASES|TIMED)[tag]
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:
        json.dump([condition,mode],f)
    class Body(Live):
        worker_flags=('--r04-'+condition,)
    b=Body(config('E02',paced=True))
    try:
        s=Session(b,'conditional')
        try:trial(s,mode,AT_LIFT if tag in TIMED else None)
        finally:s.close()
    finally:b.close()


if __name__=='__main__':
    import sys
    main(sys.argv[1])
