"""E03: G02 protocol, explicit S03 hold instead of repeated open."""
from r02_fixed import Body
from r02_s_session import Candidate
from r01_a11 import pins
from r02_loop import trial
import sys

class Inspection(Candidate):
    def actor(self,cid,name,a):
        if self.source=='deterministic' and cid.startswith('idle'):
            if name!='gripper' or a!=dict(command='open'):
                raise ValueError('unexpected wait request')
            name='maintain_pose'
            a=dict(reference='last_target',steps=12)
        return super().actor(cid,name,a)

if __name__=='__main__':
    mode=sys.argv[1]
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_clock=mode))
    try:
        s=Inspection(b,'S5')
        try:trial(s,mode)
        finally:s.close()
    finally:b.close()
