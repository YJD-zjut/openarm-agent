"""Isolated temporal control. B9 replay prefix, not autonomous."""
import json, time, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from r01_first import First
from r01_a11 import Local,pins

class Body(First):
    window46=True
    worker_flags=('--d046-375',)

def read(run):
    path=run/'tap.npz'
    deadline=time.monotonic()+10
    while not path.exists():
        if time.monotonic()>deadline:
            raise TimeoutError('no tap')
        time.sleep(.002)
    received=time.monotonic_ns()
    with np.load(path) as frame:
        if int(frame['step'])!=16 or not np.isclose(frame['time'],.8):
            raise ValueError('clock')
        return dict(received=received,captured=int(frame['capture_ns']),eef=frame['eef'].tolist())

def trial(s,mode,delay=2.2,*,absolute=False):
    s.source='replay'
    target=dict(frame='world',xyz_m=[.076,-.09,.2],yaw_world_rad=0)
    def candidate():
        info=read(s.arm.run)
        time.sleep(delay)
        return dict(**info,ready=time.monotonic_ns(),target=dict(target,xyz_m=[.076,-.09,.14]))
    def dispatch(cid,name,args):
        r=s.actor(cid,name,args)
        if r['status']!='motion_completed' or s.unknown or s.current()['locked']:
            raise RuntimeError(str(r))
        return time.monotonic_ns()
    with ThreadPoolExecutor(1) as pool:
        f=pool.submit(candidate) if mode=='D2' else None
        boundary=dispatch('prefix','move',target)
        if f is None:
            f=pool.submit(candidate)
        wait=0
        while mode!='D0' and not f.done():
            if wait>=5 or not s.current()['contact_checks']['empty']:
                raise RuntimeError('idle unavailable')
            s.source='deterministic'
            dispatch('idle'+str(wait),'gripper',dict(command='open'))
            wait+=1
        c=f.result()
        s.event('candidate_control',**c,boundary_ns=boundary,idle_segments=wait)
        err=float(np.linalg.norm(np.array(s.current()['eef'])-target['xyz_m']))
        s.event('dependency_check',absolute=absolute,previous_distance_m=err)
        if (not s.current()['contact_checks']['empty'] or
                (absolute and c['target']['frame']!='world') or
                (not absolute and err>.003)):
            raise RuntimeError('handoff dependency changed')
        s.source='replay'
        dispatch('next','move',c['target'])
        print(json.dumps(dict(mode=mode,boundary=boundary,wait=wait,**c,state=s.current())))

def main(mode,fn=trial):
    pins()
    arm=Body(dict(fixture14=4102,initial=0,r02_clock=mode))
    try:
        s=Local(arm,'S5')
        try:
            fn(s,mode)
        finally:
            s.close()
    finally:
        arm.close()

if __name__=='__main__':
    main(sys.argv[1])
