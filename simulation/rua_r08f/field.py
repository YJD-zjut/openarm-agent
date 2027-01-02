"""Use the original wrist inspection heights to cover multiple possible surfaces."""
import numpy as np
from model import pose,axes


def margins(s,items,T):
    out=[]
    for item in items:
        uv=s.projection(item,T)
        if not np.isfinite(uv).all():
            raise ValueError('nonfinite_projection')
        out.append(float(min(uv.min(),([640,480]-uv).min())))
    return out


def survey(s,items,center,R,u,q,*,all_heights=False):
    """Select a view only when it covers every hypothesis and all local legs are clear."""
    choices=[]
    winner=None
    for h in (.081,.066,.055,.045):
        T=pose(center+axes[:,2]*h,R)
        row=dict(rise=h,px=margins(s,items,T))
        choices.append(row)
        if min(row['px'])<9:
            continue
        v=u if h==.081 else s.planner.ik(T,u)
        if v is None:
            row['reason']='ik'
            continue
        if s.planner.check(s.d,[u,v,q,u]):
            row['reason']='local_sweep'
            continue
        row['reason']='clear'
        if winner is None:
            winner=(row,v)
            if not all_heights:
                break
    return winner,choices
