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


def excluded(qs,items,index,T):
    """Cheap geometric exclusion before building any scratch scene.

    At either end of the prismatic stroke each mesh is inside its compiled
    bounding sphere. The convex hull of the two spheres covers translation
    in between. The table patches are circumscribed by spheres as well.
    """
    from .observed_sweep import solid
    boxes=[]
    for k,v in enumerate(items):
        if k==index or v['edge']:continue
        F,size=solid(border(v,T))
        boxes.append((F[:3,3],np.linalg.norm(size)/2))
    if not boxes:return True
    m=default_body()
    d=mj.MjData(m)
    pads=[m.geom(g).id for g in PADS]
    for q in qs:
        d.qpos[9:16]=q
        endpoints=[]
        for slide in (.044,.012):
            d.qpos[16:18]=slide
            mj.mj_fwdPosition(m,d)
            endpoints.append(d.geom_xpos[pads].copy())
        a,b=endpoints
        for i,g in enumerate(pads):
            r=m.geom_rbound[g]+np.linalg.norm(b[i]-a[i])/2
            mid=(a[i]+b[i])/2
            if any(np.linalg.norm(pos-mid)<=r+radius for pos,radius in boxes):
                return False
    return True


def annotate(s,result,sid,view,index):
    from .entry import empty
    from rua_r08m.foundation.native import query_state
    if view!='d415' or not empty(s) or not result.get('options'):return result
    s.current(sid)
    before=query_state(s)
    visible=s.views[view]
    if len(visible)<2 or visible[index]['edge']:return result
    qs=[]
    order=[]
    keys={}
    for row in result['options']:
        uid=row['preview_id']
        owner,_,q,*_=s.plans[uid]
        if owner!=sid or s.previews[uid]!=(sid,view,index):
            raise RuntimeError('unbound_closing_preview')
        key=q.tobytes()
        if key not in keys:
            keys[key]=len(qs)
            qs.append(q.copy())
        order.append(keys[key])
    T=s.frames[view][2]
    estimates=None
    try:
        if not excluded(qs,visible,index,T):
            estimates=predict(qs,visible,index,T,expanded=True)
    except (ValueError,FloatingPointError,np.linalg.LinAlgError):
        # Optional note. Never take a missing prediction for evidence of clearance.
        estimates=None
    if before!=query_state(s):raise RuntimeError('closing preview changed state')
    s.current(sid)
    if not estimates or not any(v['first_neighbor_slider_mm'] is not None for v in estimates):
        return result
    rows=[]
    for orig,k in zip(result['options'],order,strict=True):
        v=estimates[k]
        note=dict(prediction=v['status'])
        if v['neighbor_index'] is not None:
            note.update(other_d415_index=v['neighbor_index'],
                        other_at_slider_mm=round(v['first_neighbor_slider_mm'],2))
        rows.append(dict(orig,closing_sweep=note))
    return dict(result,options=rows,closing_scope='Approximate D415 top boxes with one pixel added at '
        'each edge. Closing only. No guarantee of grip or clearance.')


class ClosingPreview:
    def preview(self,snapshot_id,view,index,*args,**kw):
        v=super().preview(snapshot_id,view,index,*args,**kw)
        return annotate(self,v,snapshot_id,view,index)
