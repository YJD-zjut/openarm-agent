"""Deterministic asynchronous handoff with explicit pose maintenance.
No model; cognition delay is a controlled timing probe, not agent ability.
"""
import sys,time,json
from concurrent.futures import ThreadPoolExecutor
from r02_fixed import Body,read
from r02_s_session import Candidate
from r01_a11 import pins

def run(mode):
 if mode not in ('D0','D1','D2'):raise ValueError(mode)
 pins();a=Body(dict(fixture14=4102,initial=0,r02_clock=mode))
 try:
  s=Candidate(a,'S5');s.source='deterministic'
  try:
   def candidate():
    info=read(a.run);time.sleep(.9)
    return dict(info,ready_ns=time.monotonic_ns(),frame='world',target=[.076,-.09,.14])
   with ThreadPoolExecutor(1) as pool:
    f=pool.submit(candidate) if mode=='D2' else None
    r=s.actor('prefix','move',dict(frame='world',xyz_m=[.076,-.09,.2],yaw_world_rad=0))
    if r['status']!='motion_completed':raise RuntimeError(r)
    boundary=time.monotonic_ns()
    if f is None:f=pool.submit(candidate)
    for i in range(4):
     if mode=='D0' or f.done():break
     r=s.actor('wait'+str(i),'maintain_pose',dict(reference='last_target',steps=12))
     if r['status']!='motion_completed':raise RuntimeError(r)
    if mode!='D0' and not f.done():
     s.event('late_candidate',dispatched=False);return
    c=f.result()
    s.event('s03_candidate',**c,boundary_ns=boundary,state=s.current(),scope='controlled delay, no model')
    # Re-authorize the unchanged absolute point against current measured state.
    r=s.actor('next','move',dict(frame='world',xyz_m=c['target'],yaw_world_rad=0))
    print(json.dumps(dict(mode=mode,candidate=c,result=r)),flush=True)
  finally:s.close()
 finally:a.close()
if __name__=='__main__':run(sys.argv[1])
