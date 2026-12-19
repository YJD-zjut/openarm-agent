"""Opt-in sim-only D14. Close with feedback to the measured dispatch pose."""
import numpy as np
from scipy.spatial.transform import Rotation as R
from limits13 import check

def enabled(cfg,first,fixture,cap,index):
    if (not first or not fixture or cap!=375 or index!=0 or
        cfg!=dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured')):
        raise ValueError('unsupported D14 scope')
    return True

def close(state,step,servo,base,surface,*,jaw=1,updates=None,damping=None,upper=None):
    from r01_a11_guard import reserve
    initial=state()
    target=np.array(initial['eef'],copy=True)
    check(target,base,surface,upper=upper)
    rot=R.from_quat(initial['quat'])
    servo.lag=np.zeros(3)
    for _ in range(reserve({'grip':jaw}) if updates is None else updates):
        now=state()
        prior=now['eef'].copy()
        w=(rot*R.from_quat(now['quat']).inv()).as_rotvec()
        b,u=servo.propose(target-prior)
        if damping is not None:
            from r03f_damping import corrected
            controller,velocity,dt=damping
            u=corrected(controller,dt,velocity(),u)
        step(np.r_[u,np.clip(w*3.5,-.35,.35),jaw])
        servo.record(b,u,state()['eef']-prior)
