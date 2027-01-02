"""Grasp preview on observed tops only, no scene handles or live planner.

Compare open, closing and first pad contacts, following MoveIt Grasps'
closed-state check. Resolve intermediate positions with the same MuJoCo
finger meshes. A static, symmetric hand is a hypothesis, not a guarantee.
"""
import numpy as np
from model import K
from plan import mj,PADS,fk
from .observed_sweep import scene
from rua_r08m.free_sweep import default_body


def border(w,T):
    # One depth pixel per side as a sensitivity check: general09.patches
    # uses adjacent depth differences and omits the border. Not a margin.
    z=float((np.array(w['top'])-T[:3,3])@T[:3,2])
    if not 0<z<=3:raise ValueError('unobserved depth')
    pitch=z/min(K['d415']['fx'],K['d415']['fy'])
    return dict(w,span=[a+2*pitch for a in w['span']])


def scan(m,d,q,names):
    d.qpos[9:16]=q
    pads={m.geom(g).id:g for g in PADS}
    surfaces={m.geom('block'+str(k)).id:k for k in range(len(names))}
    # Same 650 ms open-to-close reference and actual mesh geometry. The
    # values label slider positions only. No dynamics or force inference.
    open_m=float(m.actuator_ctrlrange[15,1])
    if m.opt.timestep!=.001 or open_m!=.044:
        raise ValueError('unrecognized hand')
    tips={}
    for t in np.linspace(0.,1.,651):
        slide=open_m+(.012-open_m)*t*t*(3-2*t)
        d.qpos[16:18]=slide
        mj.mj_fwdPosition(m,d)
        for c in d.contact:
            a,b=c.geom
            if b in pads:a,b=b,a
            if a not in pads or b not in surfaces:continue
            pair=(surfaces[b],pads[a])
            if pair not in tips:
                tips[pair]=float(slide*1000)
        if all((0,p) in tips for p in pads.values()):break
    target=[u for (k,_),u in tips.items() if k==0]
    others=[(u,names[k]) for (k,_),u in tips.items() if k!=0]
    outside=max(others,default=(None,None))
    if others and (not target or outside[0]>=max(target)):
        status='neighbor_before_or_with_target'
    elif others:
        status='neighbor_in_closing_region'
    elif len(target)<2:
        status='incomplete_target'
    else:
        status='target_only_in_sweep'
    return dict(status=status,first_target_slider_mm=max(target,default=None),
        second_target_slider_mm=min(target) if len(target)==2 else None,
        first_neighbor_slider_mm=outside[0],neighbor_index=outside[1])


def predict(qs,visible,index,T,expanded=False):
    """D415 indices and corresponding executed-plan hypotheses in the same order."""
    target=visible[index]
    others=[k for k,w in enumerate(visible) if k!=index and not w['edge']]
    if not qs or target['edge'] or not others:return None
    base=mj.MjData(default_body())
    base.qpos[9:16]=qs[0]
    mj.mj_kinematics(default_body(),base)
    end=fk(base)
    names=[index]+others
    items=[border(visible[k],T) if expanded else visible[k] for k in names]
    d,p,stats=scene(np.r_[qs[0],.044],end,end,items[0],items[1:])
    if stats['moving_patch_match'] or stats['fixed_patches']!=len(others):
        return None
    return [scan(p.m,d,q,names) for q in qs]
