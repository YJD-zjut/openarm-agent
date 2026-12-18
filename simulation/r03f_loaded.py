"""EXP02-F2. Fixed lift, real in-flight reader. Never commands release."""
from concurrent.futures import ThreadPoolExecutor
import sys,time
import numpy as np
from r02_live import message,request,tools
from r03e_prefix import Body,config,pins,replay,load
from r03f_motion import Feedback

class Loaded(Body):
    worker_flags=('--fs-clock-375',)

def propose(run,epoch,*,reader=request):
    path=run/'tap.npz'
    until=time.monotonic()+15
    while not path.exists():
        if time.monotonic()>until:raise TimeoutError('no tap')
        time.sleep(.002)
    info=dict(received=time.monotonic_ns(),epoch=epoch)
    with np.load(path) as tap:
        if int(tap['step'])!=75 or not np.isclose(tap['time'],3.75):raise ValueError('capture')
        info.update(captured=int(tap['capture_ns']))
        image=message(tap)
    system=('Panda simulation. During capture a previously commanded move towards world '
        '[0.013,0.0448,0.095] m yaw 0 is in progress after a close. The outcome is unknown. '
        'Images: agentview then wrist. TCP world m, quaternion xyzw, velocity prior 50ms m/s. '
        'After the move the controller may maintain its target with drift while you decide. '
        'Select one next action after motion, using observe, read_body_state, or absolute '
        'world move only. Or give a plain text answer or abstain. Do not assume success.')
    task='Keep the blue cube held above the table. Determine whether it is actually held. Do not place or release.'
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=1024,
              messages=[dict(role='system',content=system),dict(role='user',content=task),image],
              tools=[tools[i] for i in (0,2,3)])
    return reader(run,wire,info,1,0)

def airborne(s):
    x=s.current()
    f=x['contact_checks']
    if (s.unknown or x['locked'] or x['status']!='confirmed' or f['empty']
        or not f['opposed_recent'] or f['supported']):
        raise RuntimeError('no confirmed handoff')
    return x

def deliver(s,proposal,epoch,source='self'):
    x=airborne(s)
    if proposal['epoch']!=epoch:return 'cancelled'
    if proposal['call'] is None:return 'answer'
    cid,name,args=proposal['call']
    if name not in ('observe','read_body_state','move') or (name=='move' and args.get('frame')!='world'):
        return 'unsupported'
    s.source=source
    s.event('consume_candidate',step=x['steps'],epoch=epoch,cid=cid)
    return s.actor(cid,name,args)['status']

def trial(s,mode,*,reader=request,source='self'):
    with ThreadPoolExecutor(1) as pool:
        epoch=1
        def launch():return pool.submit(propose,s.arm.run,epoch,reader=reader)
        future=launch() if mode=='async' else None
        replay(s,'ES10')
        s.event('loaded_boundary',step=airborne(s)['steps'])
        if future is None:future=launch()
        for i in range(11):
            state=airborne(s)
            if future.done():
                proposal=future.result()
                s.event('loaded_arrival',step=state['steps'],ready_ns=proposal['ready_ns'])
                status=deliver(s,proposal,epoch,source)
                s.event('loaded_outcome',status=status,step=s.current()['steps'])
                return
            if i==10:
                epoch+=1
                s.event('expired',step=state['steps'],epoch=epoch)
                s.event('loaded_outcome',status=deliver(s,future.result(),epoch,source),step=state['steps'])
                return
            s.source='deterministic'
            r=s.actor('wait'+str(i),'maintain_pose',dict(reference='last_target',steps=12))
            if r['status']!='motion_completed':raise RuntimeError('wait interrupted')

if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('serial','async'):raise ValueError('mode')
    pins()
    load('ES10')
    b=Loaded(config('E02'))
    try:
        s=Feedback(b,'plan')
        try:trial(s,mode)
        finally:s.close()
    finally:b.close()
