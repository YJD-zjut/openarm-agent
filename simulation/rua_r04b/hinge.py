"""Optional, retrospective hand-motion hypothesis with an explicit change point."""
import numpy as np
from agent import spec
from rua_r04b.anchor import at,frame,tcp

def project(seed,anchor,obs,pixel):
    x,y=pixel
    seed.region([x,y,x+1,y+1])
    if not seed.view.valid[y,x]: raise ValueError('missing_seed_depth')
    if not seed.identity.time_s<=anchor.identity.time_s<=obs.identity.time_s:
        raise ValueError('invalid_time_order')
    for view in (anchor,obs):
        if (seed.identity.frame,seed.body['body_id'])!=(view.identity.frame,view.body['body_id']):
            raise ValueError('incompatible_basis')
    pos=seed.view.xyz[y,x]
    rigid=(tcp(obs)@np.linalg.solve(tcp(anchor),np.r_[pos,1]))[:3]
    return dict(static=at(obs,pos),after_anchor=at(obs,rigid),
                anchor_fingers=anchor.body['finger_contacts'],fingers=obs.body['finger_contacts'],
                identity=None,load=None)

def interval(s,reference,seed_revision,pixel,anchor_revision,revisions):
    _,seed=frame(s,reference,seed_revision)
    _,anchor=frame(s,reference,anchor_revision)
    rows=[]
    for rev in revisions:
        e,obs=frame(s,reference,rev)
        rows.append(dict(revision=rev,sim_s=e['time_s'],camera=e['camera'],sample=e['state_id'],
                         **project(seed,anchor,obs,pixel)))
    return dict(reference=reference,seed_revision=seed_revision,pixel=pixel,
                anchor_revision=anchor_revision,anchor_s=anchor.identity.time_s,
                rows=rows,action_snapshot=False,executed=False,
                meaning='Stationary until anchor, then rigid to TCP vs always stationary. Neither is a tracked ID or evidence of load. Slip, occlusion and release can invalidate either hypothesis. Negative residual means a closer observed surface (m).')

class DelayedAnchor:
    def setup(self):
        cfg,tools,goal,budget=super().setup()
        rev=dict(type='integer',minimum=1)
        args=dict(reference=dict(type='string',minLength=1),seed_revision=rev,anchor_revision=rev,
                  pixel=dict(type='array',items=dict(type='integer',minimum=0),minItems=2,maxItems=2),
                  revisions=dict(type='array',items=rev,minItems=1,uniqueItems=True))
        tools.append(spec('compare_motion_interval','回看已录图。假设种子像素的表面先静止、从自选anchor_revision才随TCP运动，与全程静止对比。仅几何假设，不授权操作。',args,list(args)))
        return cfg,tools,goal,budget

    def call(self,s,n,a,ev):
        if n!='compare_motion_interval':return super().call(s,n,a,ev)
        try:return interval(s,**a)
        except (ValueError,IndexError,KeyError,OSError) as error:return dict(error=str(error),dispatched=False)
