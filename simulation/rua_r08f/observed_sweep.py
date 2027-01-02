"""Provisional OpenArm sweeps on a NEW scene made only of measured top patches.

Same-table rectangular hypotheses. Reuse the native IK, loaded transport,
lower and open retreat planner. Never attach to a real scene or consult
its contact flags, layout, object handles, motions or task. No second writer.
"""
from collections import Counter
import numpy as np
from scipy.spatial.transform import Rotation
from model import axes,pose,make
from plan import Planner,fk,mj
from general09 import patches
from transport08 import routes
from rua_r08m.foundation.plane import offset
from .follow import pixels
from .support_map import ORIGIN,measured


def solid(w):
    # Box from a visible top down to the calibrated table. Unknown underside.
    x,y=w['span']
    height=w['height']
    if (w['edge'] or not np.isfinite([*w['top'],x,y,height,w['yaw']]).all()
            or not (0<x<=.22 and 0<y<=.22 and 0<height<=.18)):
        raise ValueError('unknown box')
    T=pose(w['top']-axes[:,2]*height/2,axes@Rotation.from_euler('z',w['yaw']).as_matrix())
    return T,[x,y,height]


def scene(q,end,close,wrist,visible,*,moving=None):
    # Exclude only a unique patch consistent with the measured motion of
    # the selected top, using the original general09.inspect_scene tolerance.
    partial=[v for v in visible if v['edge']]
    intact=[v for v in visible if not v['edge']]
    transfer=end@np.linalg.inv(close)
    predicted=(transfer@np.r_[wrist['top'],1.])[:3]
    nearby=[v for v in intact if np.linalg.norm(v['top']-predicted)<.009 and
            np.max(abs(np.sort(v['span'])-np.sort(wrist['span'])))<.009]
    if moving is not None:
        if (not any(v is moving for v in intact)
                or any(v is not moving for v in nearby)):
            raise ValueError('conflicting depth associations')
        nearby=[moving]
    if len(nearby)>1:raise ValueError('ambiguous moving surface')
    others=[v for v in intact if not nearby or v is not nearby[0]]
    T,dims=solid(wrist)
    blocks=[(transfer@T,dims)]+[solid(v) for v in others]
    if not (len(q)==8 and np.isfinite(q).all()):
        raise ValueError('missing measured joints')
    m=make(dict(objects=[[0.,0.,0.,'grey'] for _ in blocks],
                shapes09=[['box',size] for _,size in blocks]))
    d=mj.MjData(m)
    d.qpos[:9]=[0.,0.,0.,1.57,0.,0.,0.,.044,.044]
    d.qpos[9:17]=q
    d.qpos[17]=q[-1]
    for j,(A,_) in enumerate(blocks):
        k=18+7*j
        d.qpos[k:k+7]=np.r_[A[:3,3],np.roll(Rotation.from_matrix(A[:3,:3]).as_quat(),1)]
    mj.mj_forward(m,d)
    if not np.allclose(fk(d),end,atol=1e-8,rtol=0):
        raise ValueError('inconsistent FK')
    p=Planner(m)
    p.allowed='block0'  # scratch geometry allocated above, not a scene identity
    p.payload=(18,np.linalg.inv(close)@T)
    p.explain_sweep=True
    return d,p,dict(fixed_patches=len(others),edge_patches_omitted=len(partial),
                    moving_patch_match=bool(nearby))


def preview(run,cid,r,close,wrist,*,details=None,proposal=None):
    ref=close['plane_reference']
    t=close['finished_time']
    A=np.array(close['actual_tcp'])
    if (close['label']!='close' or ref['at_s']!=t or not ref['applied']
            or ref['source']!='encoder FK, calibrated table' or not ref['same_table_hypothesis']
            or abs(offset(A)-ref['estimated_offset_m'])>1e-10
            or r['motion_readback']['phases'][-2]['phase']!='close'
            or r['motion_readback']['phases'][-2]['t_s']!=round(t,6)
            or np.round(A[:3,3],6).tolist()!=r['motion_readback']['phases'][-2]['tcp_base_m']):
        raise ValueError('missing corresponding close')
    high,low=ref['observed_height_m'],ref['estimated_offset_m']
    obs=measured(run,cid,r,high,low,wrist,proposal=proposal)
    return sweep_view(run,cid,r,A,wrist,obs,high,low,details=details)


def sweep_view(run,cid,r,A,wrist,obs,high,low,*,details=None,associate=None):
    fixed,meta=pixels(run,obs['source'])
    end=np.array(meta['T_base_tcp'])
    if not (meta['call_id']==cid and meta['public']==r['feedback_end']):
        raise ValueError('changed exposure')
    q=np.r_[meta['q_rad'],meta['public']['slider_mm']*.001]
    surfaces=patches(fixed,'d415',members=(members:=[]) if associate else None)
    moving=associate(fixed,end,A,wrist,surfaces,members) if associate else None
    d,p,association=scene(q,end,A,wrist,surfaces,moving=moving)
    data=[]
    for row in obs['rows']:
        xy=np.array(row[:2])
        z=ORIGIN[2]-axes[:2,2]@(xy-ORIGIN[:2])/axes[2,2]
        trace=[]
        route=routes(p.m,d,end[:3,:3],xy,z,q[:7].copy(),p,trace,high,
                     lower_tcp_above_table=low)
        stages=Counter(v['result'] for v in trace)
        if route is None:
            result=','.join(s for s in stages if not s.endswith('_ik')) or 'ik'
        else:
            result='nominal'
        data.append([*row,result])
        if details is not None:details.append(trace)
    return dict(obs,**association,rows=data,columns=obs['columns']+', box sweep',
        scope='D415+D435 after lift. Sparse body IK. Assume the wrist top is a rigid box still held. '
              'Test carry, lower and open retreat against visible D415 top boxes. '
              'Window from top diagonal. Raised includes hand. Unseen geometry, grip and support unknown. '
              'Not permission. Other XY possible.')


def level_preview(*args,details=None):
    """Only visible proposals. Retain every row and fall back on no route."""
    from .level_sample import propose
    trace=[]
    src=preview(*args,details=trace,proposal=propose)
    rows=src['rows']
    if not any(r[-1]=='nominal' for r in rows):
        # A sparse optical sample says nothing about unsampled possibilities.
        return preview(*args,details=details)
    if any(r[4:7]!=[src['window_cells'],0,0] or len(r)!=8 for r in rows):
        raise ValueError('inconsistent level counts')
    if details is not None:details.extend(trace)
    # Avoid repeating the same full window counts for every measured point.
    return dict(src,rows=[r[:4]+r[7:] for r in rows],
        columns='Base XY m, nearest edge mm, visible level square side mm, box sweep',
        each_window_level_raised_unknown=[src['window_cells'],0,0])


def attach(runtime,cid,value):
    """Optional enrichment after a bound return. Never export the private scene."""
    from time import monotonic_ns
    from zipfile import BadZipFile
    import cv2
    from rua_r08m.foundation.native import query_state
    from .cell_view import exact
    s=runtime.sim
    key=value.get('attempt_id')
    if (not key or runtime.terminal or runtime.owner.isolated or runtime.owner.busy
            or s.locked or not s.ops or not isinstance(value.get('feedback_end'),dict) or not value['feedback_end'].get('evidence_id')
            or value.get('status')!='completed' or value.get('execution_unknown')
            or value.get('halted') is not False or value.get('partial') is not False
            or value.get('dispatched') is False):
        return value
    op=s.ops[-1]
    original=runtime.receipts.get(cid)
    if (not original or not exact(original,{k:v for k,v in value.items() if not k.startswith('_')})
            or op.get('attempt_id')!=key or op.get('tool')!='execute_grasp_attempt'
            or op.get('status')!='completed' or not op.get('alignment')
            or not op.get('stages') or op['stages'][-2:]!=['close','lift']
            or op.get('operation_number')!=len(s.ops) or value.get('operation_number')!=len(s.ops)
            or op['actual_after']['sim_time']!=s.d.time):
        return value
    before=query_state(s)
    start=monotonic_ns()
    try:
        # Only the same calibrated height used by the existing body query,
        # the measured close FK and the observed wrist patch. Never read
        # a simulator object ID, payload binding or contact attribute.
        wrist=op['alignment']['estimate']['d435']
        close,=[z for z in s.stages if z['label']=='close'
                and op['actual_before']['sim_time']<=z['initial_time']<s.d.time]
        read=level_preview if getattr(getattr(runtime,'actor',None),'level_sampling',False) else preview
        clip=read(s.run,cid,original,close,wrist)
    except (ArithmeticError,RuntimeError,KeyError,AttributeError,TypeError,ValueError,
            OSError,IndexError,cv2.error,np.linalg.LinAlgError,BadZipFile) as exc:
        clip=None
        error=type(exc).__name__
    if before!=query_state(s):
        raise RuntimeError('support query changed state')
    runtime.emit('measured_support',cid=cid,attempt=key,started_ns=start,
                 elapsed_ns=monotonic_ns()-start,source=value['feedback_end']['evidence_id'],
                 error=None if clip is not None else error)
    if clip is None:return value
    runtime.receipts[cid]=dict(original,support_map=clip)
    return dict(value,support_map=clip)
