"""Candidate for the already authorized, post-release withdrawal only."""
import sys
import numpy as np
from plan import fk, mj
from backend import put
from rua_f.fixed import Measured,run


class CartesianExit:
    def move(self,q,f,label):
        if label=='withdraw':
            if self.planner.allowed or self.planner.payload or self.locked:
                raise ValueError('withdraw_state')
            # Keep the measured low attitude for the first half of vertical travel.
            # The original high goal and all short-segment checks remain in force.
            low=fk(self.d).copy()
            scratch=self.planner.test
            scratch.qpos[:]=self.d.qpos
            scratch.qpos[9:16]=q
            mj.mj_kinematics(self.m,scratch)
            high=fk(scratch).copy()
            if high[2,3]<=low[2,3]:
                raise ValueError('not_up')
            mid=low.copy()
            mid[2,3]=(low[2,3]+high[2,3])/2
            qa=self.d.qpos[9:16].copy()
            via=self.planner.ik(mid,qa)
            if via is None or self.planner.check(self.d,[qa,via,q]):
                raise ValueError('withdraw_path_unavailable')
            adjust=getattr(self,'withdrawal_midpoint',None)
            if adjust is not None:
                # Test the existing waypoint first. A proposed replacement
                # gets its own sweep to the same final high goal.
                mid,via=adjust(low.copy(),mid.copy(),qa.copy(),via.copy())
                if via is None or self.planner.check(self.d,[qa,via,q]):
                    raise ValueError('withdraw_path_unavailable')
            put(self.run/f'exit-{len(self.stages)}.json',
                dict(start=low.tolist(),via=mid.tolist(),end=high.tolist()))
            super().move(via,f,'withdraw_vertical')
        return super().move(q,f,label)


class Candidate(CartesianExit,Measured):
    pass


if __name__=='__main__':
    run(sys.argv[1],Candidate)
