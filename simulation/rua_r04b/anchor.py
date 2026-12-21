"""Inspect an observed surface under alternative motion hypotheses. Never provides a label."""
import numpy as np
from scipy.spatial.transform import Rotation
from agent import spec
from rua_r04.history import frame

def tcp(obs):
    T=np.eye(4)
    T[:3,:3]=Rotation.from_quat(obs.body['quat_xyzw']).as_matrix()
    T[:3,3]=obs.body['tcp_m']
    return T

def at(obs,xyz):
    T=np.asarray(obs.view.source['T_base_camera'])
    v=T[:3,:3].T@(xyz-T[:3,3])
    if not np.isfinite(v).all() or v[2]<=0:return dict(status='behind')
    u=obs.K@v/v[2]
    x,y=map(int,np.rint(u[:2]))
    z=obs.view.depth
    if not (0<=x<z.shape[1] and 0<=y<z.shape[0]):return dict(status='outside')
    if not obs.view.valid[y,x]:return dict(status='missing_depth',pixel=[x,y])
    sl=np.s_[max(0,y-1):y+2,max(0,x-1):x+2]
    d=z[sl][obs.view.valid[sl]]
    return dict(status='measured',pixel=[x,y],rgb=obs.rgb[y,x].tolist(),
                depth_residual_m=float(z[y,x]-v[2]),depth_span_m=float(np.ptp(d)),valid=int(d.size),
                surface_distance_m=float(np.linalg.norm(obs.view.xyz[y,x]-xyz)))

def compare(seed,obs,pixel):
    if (seed.identity.frame!=obs.identity.frame or seed.body['body_id']!=obs.body['body_id']
            or seed.identity.time_s>obs.identity.time_s):
        raise ValueError('incompatible_basis')
    x,y=pixel
    seed.region([x,y,x+1,y+1])
    if not seed.view.valid[y,x]:raise ValueError('missing_seed_depth')
    pos=seed.view.xyz[y,x]
    rigid=(tcp(obs)@np.linalg.solve(tcp(seed),np.r_[pos,1]))[:3]
    return dict(static=at(obs,pos),rigid_tcp=at(obs,rigid),dt_s=obs.identity.time_s-seed.identity.time_s,
                fingers=obs.body['finger_contacts'],identity=None,load=None)

def trace(s,reference,seed_revision,pixel,revisions):
    origin,seed=frame(s,reference,seed_revision)
    rows=[]
    for rev in revisions:
        e,obs=frame(s,reference,rev)
        if e['run']!=origin['run']:raise ValueError('different_run')
        rows.append(dict(revision=rev,sim_s=e['time_s'],camera=e['camera'],sample=e['state_id'],
                         **compare(seed,obs,pixel)))
    return dict(reference=reference,seed_revision=seed_revision,pixel=pixel,rows=rows,action_snapshot=False,
            meaning='Two projections of one historical surface sample. Residual = observed minus predicted axial depth (m); negative may indicate occlusion. Mixed depth possible. Same colour or depth does not prove identity. No interpolation or action rights.')

class Evidence:
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        rev=dict(type='integer',minimum=1)
        api.append(spec('compare_views','只读。选择已录帧中的像素，在指定各帧比较固定于Base与固定于手两种假设下的投影、颜色及深度残差。可跨相机，不能确认同物或承载。',
            dict(reference=dict(type='string',minLength=1),seed_revision=rev,
                 pixel=dict(type='array',items=dict(type='integer',minimum=0),minItems=2,maxItems=2),
                 revisions=dict(type='array',items=rev,minItems=1,uniqueItems=True)),
            ['reference','seed_revision','pixel','revisions']))
        return cfg,api,prompt,budget

    def call(self,s,n,a,ev):
        if n=='compare_views':
            try:return trace(s,**a)
            except (ValueError,IndexError,KeyError,OSError) as ex:return dict(error=str(ex),dispatched=False)
        out=super().call(s,n,a,ev)
        if n=='get_robot_snapshot' and out.get('snapshot_id'):
            t=float(s.d.time)
            last=getattr(self,'last_query',None)
            self.last_query=(out['snapshot_id'],t)
            out=dict(out,clock=dict(source='simulation',sample_s=t,previous_query=last,
                     delta_s=None if last is None else t-last[1],recording_active=s.stream is not None,
                     note='采样与推理不推进物理时间，同刻重复取图不能补回过去的运动帧。'))
        return out
