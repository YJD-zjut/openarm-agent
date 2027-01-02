"""Second-pass KDL proposals at the caller's own support XY.

MoveIt Task Constructor uses multiple IK states at a place frame. Reuse
the monitor's installed KDL solver and the same transport08 acceptance
checks. A proposal is not an actuator command or evidence of free space.
"""
from collections import Counter
import numpy as np
from scipy.spatial.transform import Rotation

from model import pose
from transport08 import check_pick_place
from rua_r08m.foundation.upstream import Chain


def directions(original):
    # Try the original orientation family first. For unconstrained yaw add
    # half turns and quarter turns from MTC, and its uniform ten-way family.
    # Never flip the hand, change tilt, or use object symmetry as truth.
    a=tuple(original)
    return dict.fromkeys((*a,90,-90,180,36,-36,72,-72,108,-108,144,-144))


def solutions(chain,planner,goal,seed):
    poses=[]
    for p in chain.solutions(goal,seed):
        v=planner.ik(goal,np.array(p['q']))
        if v is not None:
            poses.append((p['seed'],v))
    return poses


def rank(high,low,seed):
    # Joint distance of carry, descent and reverse withdrawal in the
    # native model. Score proposals only. Legality is checked separately.
    for i,u in high:
        carry=np.linalg.norm(u-seed)
        for j,q in low:
            yield float(carry+2*np.linalg.norm(u-q)),i,j,u,q


def search(m,start,R,xy,z,seed,planner,history,height,lower,*,wide=True):
    if (not history or any(s.get('result') not in ('transport_ik','support_ik',
            'carry_blocked','lower_blocked','withdraw_blocked') for s in history)):
        raise ValueError('not an exhausted standard placement')
    if not np.isfinite([*xy,z,height,lower]).all() or not 0<lower<=height:
        raise ValueError('invalid support geometry')
    chain=Chain(m)
    original=tuple(v['yaw_delta_deg'] for v in history)
    checks=[]
    for deg in (directions(original) if wide else original):
        rot=Rotation.from_euler('z',deg,degrees=True).as_matrix()@R
        high=solutions(chain,planner,pose([*xy,z+height+.071],rot),seed)
        low=solutions(chain,planner,pose([*xy,z+lower],rot),seed)
        row=dict(yaw_delta_deg=deg,initial_family=deg in original,high=len(high),
                 low=len(low),checks=Counter())
        checks.append(row)
        for cost,i,j,u,q in sorted(rank(high,low,seed),key=lambda p:p[0]):
            step=dict(yaw_delta_deg=deg,source='kdl',high_seed=i,low_seed=j,
                      joint_cost_rad=cost,lower_tcp_above_table_m=lower)
            ok=check_pick_place(m,start,seed,u,q,planner,step)
            row['checks'][step['result']]+=1
            if ok:
                row['accepted']=step
                return (u,q),checks
            if 'first_predicted_pair' in step:
                row.setdefault('first_predicted_pair',step['first_predicted_pair'])
    return None,checks
