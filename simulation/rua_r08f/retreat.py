"""One optional open-jaw retreat. No target, contacts, new user goal or release."""
from .axis_timing import CoordinatedExit


def hand_relative(low,rise):
    # MoveIt Task Constructor MoveRelative in hand frame -Z. Preserve
    # the original intermediate altitude and the original terminal goal.
    axis=-low[:3,2]
    if not (rise>0 and axis[2]>0):
        raise ValueError('not_up')
    mid=low.copy()
    mid[:3,3]+=axis*(rise/axis[2])
    return mid


class HandExit(CoordinatedExit):
    timing_mode='balanced'

    def withdrawal_midpoint(self,low,mid,qa,via):
        goal=hand_relative(low,mid[2,3]-low[2,3])
        return goal,self.planner.ik(goal,qa)
