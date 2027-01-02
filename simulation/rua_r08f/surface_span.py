"""Compare existing D415 returns after a lift and after a later placement.

A gap stays a gap. No motion authorizations, interpolation through occlusion,
identity claims, task labels, simulator objects or contact channels.
"""
import numpy as np
from general09 import patches
from .cell_view import exact
from .follow import pixels
from .scene_history import SceneTableManager,consistent,detection,mm
from .target_track import ASSOCIATION_M,PatchTrack,compatible,table_optics


def ends(receipts,cid):
    """Walk actual returned operations; don't join across a new grasp or release."""
    current=receipts[cid]
    if (current.get('status')!='completed' or 'release' not in current.get('stages',())
            or current.get('partial') is not False or not current.get('feedback_end')):
        return
    ops={}
    for key,r in receipts.items():
        if r.get('attempt_id') and type(r.get('operation_number')) is int:
            i=r['operation_number']
            if i in ops:return
            ops[i]=(key,r)
    n=current['operation_number']
    if n not in ops or ops[n][0]!=cid:return
    for i in range(n,0,-1):
        if i not in ops:return
        key,r=ops[i]
        if (r.get('execution_unknown') or r.get('halted') is not False or
                r.get('status') not in ('completed','stopped') or r.get('dispatched') is False):
            return
        if i==n:continue
        stages=r.get('stages',())
        if 'release' in stages:return
        if 'close' in stages or 'lift' in stages:
            if (r['status']=='completed' and r.get('partial') is False
                    and 'lift' in stages and r.get('feedback_end')):
                return ops[i],ops[n]
            return


def visible(path,key,r):
    p=r['feedback_end']
    frame,meta=pixels(path,p['evidence_id'])
    if (meta['call_id']!=key or not exact(p,meta['public']) or p['phase']!='after_return'
            or p['operation']!=r['operation_number'] or p['attempt_id']!=r['attempt_id']
            or not np.isfinite(p['sim_s'])):
        raise ValueError('unbound camera return')
    # The fixed-camera shortcut is valid only at the declared calibration.
    from io import BytesIO
    from hashlib import sha256
    b=(path/'feedback'/p['evidence_id']/'d415.npz').read_bytes()
    if sha256(b).hexdigest()!=meta['views']['d415']['packet_sha256']:
        raise ValueError('changed packet')
    with np.load(BytesIO(b),allow_pickle=False) as packet:
        if not np.array_equal(packet['K'],table_optics(frame[2])[0]):
            raise ValueError('changed intrinsic')
    motion=r.get('motion_readback') or {}
    if (round(motion['end_s'],6)!=p['sim_s'] or
            not exact(motion['observed_end']['tcp_base_m'],p['tcp_base_m'])):
        raise ValueError('wrong return time or pose')
    return frame,p


def exclusive(first,second):
    """Require reciprocal uniqueness with the original RGB-D metric."""
    pairs={(i,j) for i,(a,s,_) in enumerate(first) for j,(b,t,_) in enumerate(second)
           if compatible(a,b,s.anchor) and compatible(b,a,t.anchor)}
    return {i:j for i,j in sorted(pairs) if sum(i==k or j==l for k,l in pairs)==1}


def seen(f,sid):
    items=patches(f,'d415',members=(masks:=[]))
    return [(p,PatchTrack(f,sid,i,p,k),k) for i,(p,k) in
            enumerate(zip(items,masks,strict=True)) if not p['edge']]


def clear_rays(before,after,k):
    a,b=before[k],after[k]
    valid=np.isfinite(a)&np.isfinite(b)&(a>0)&(b>0)
    return [int((valid&(b-a>ASSOCIATION_M)).sum()),int(valid.sum()),int(a.size)]


def heights(frame):
    from .support_map import heightmap
    return heightmap(frame[1],table_optics(frame[2])[0],frame[2])


def changed_cells(frame,item,home,other,direction):
    # Project only the actual measured top pixels. Never fill a hidden part
    # by drawing the enclosing box, even if the endpoints otherwise match.
    from model import K
    from vision import project
    from .landing_area import footprint
    from .support_map import BAND
    xyz=project(frame[1],frame[2],K['d415'])[item[2]]
    cells=footprint(xyz).astype(bool)
    observed=cells&(np.abs(home-item[0]['height'])<=BAND)
    valid=observed&np.isfinite(other)
    level=valid&(np.abs(other)<=BAND)
    return dict(top_height_mm=round(item[0]['height']*1000,2),top_cells=int(observed.sum()),
                seen_other_time=int(valid.sum()),**{direction:int(level.sum())})


def compare(left,right,*,details=None,grid=False):
    f,p=left
    g,q=right
    if (p['sim_s']>=q['sim_s'] or p['evidence_id']==q['evidence_id']
            or f[1].shape!=g[1].shape or not np.allclose(f[2],g[2],atol=1.e-10,rtol=0)):
        raise ValueError('inconsistent endpoints')
    a,b=seen(f,p['evidence_id']),seen(g,q['evidence_id'])
    pairs=exclusive(a,b)
    table=SceneTableManager()
    first=[detection(i,item,k) for i,(item,_,k) in enumerate(a)]
    second=[detection(i,b[j][0],b[j][2]) for i,j in pairs.items()]
    initial,_=table.update_detections(first,frame_seq=1,t=p['sim_s'])
    final,shifts=table.update_detections(second,frame_seq=2,t=q['sim_s'])
    old={v.label:v for v in initial.elements.values()}
    now={v.label:v for v in final.elements.values() if v.snapshot_seq==2}
    rows=[]
    maps=None
    for i,j in pairs.items():
        k=str(i)
        src,tgt=a[i],b[j]
        delta=np.subtract(tgt[0]['top'],src[0]['top'])
        dist=float(np.linalg.norm(delta[:2]))
        prev=clear_rays(f[1],g[1],src[2])
        new=clear_rays(g[1],f[1],tgt[2])
        same=consistent(k,old,now,second)
        hit=same and now[k].ref in dict(shifts) and dist>ASSOCIATION_M
        if details is not None:
            details.append(dict(source=i,index=j,distance_mm=1000*dist,
                first_mm=mm(src[0]['top']),second_mm=mm(tgt[0]['top']),
                farther=prev,nearer=new,consistent=same,detected=hit))
        if grid and (hit or details is not None):
            if maps is None:maps=heights(f),heights(g)
            witness=dict(old_footprint=changed_cells(f,src,*maps,'top_to_table_cells'),
                         new_footprint=changed_cells(g,tgt,*maps[::-1],'table_to_top_cells'))
            if details is not None:details[-1].update(witness)
        if not hit:continue
        rows.append(dict(rgb=[src[0]['rgb'],tgt[0]['rgb']],before_mm=mm(src[0]['top']),
                         after_mm=mm(tgt[0]['top']),xy_shift_mm=round(1000*dist,1),
                         farther_at_old=prev,nearer_at_new=new))
        if grid:
            for name in ('farther_at_old','nearer_at_new'):
                rows[-1].pop(name)
            rows[-1].update(witness)
    if rows:
        if grid:
            from .support_map import BAND,PIXEL
            return dict(camera='d415',historical=True,same_base_camera_pose=True,
                endpoints=[{k:r[k] for k in ('operation','sim_s','evidence_id')} for r in (p,q)],
                scope='After lift vs after placement. Matched RGB top centers in Base mm. '
                      'Only measured depth cells count. Identity, contact, path and cause unknown.',
                cell_mm=1000*PIXEL,table_band_mm=1000*BAND,comparisons=rows)
        return dict(camera='d415',historical=True,
            endpoints=[{k:r[k] for k in ('operation','sim_s','evidence_id')} for r in (p,q)],
            scope='Measured top centers, Base mm, after lift and after placement. '
                  'RGB/shape matches only. Rays: changed/valid/total. '
                  'Identity, intervening path, contact and cause unknown.',
            comparisons=rows)


def measure(path,bound,*,details=None,grid=False):
    return compare(*(visible(path,*item) for item in bound),details=details,grid=grid)


def attach(runtime,cid,value):
    """Read already-returned images only. Do not capture or change the current lease."""
    from time import monotonic_ns
    from zipfile import BadZipFile
    import cv2
    from rua_r08m.foundation.native import query_state
    if (value.get('status')!='completed' or not value.get('attempt_id') or
            runtime.terminal or runtime.owner.isolated or runtime.owner.busy or runtime.sim.locked):
        return value
    s=runtime.sim
    original=runtime.receipts[cid]
    if (not exact(original,{k:v for k,v in value.items() if not k.startswith('_')})
            or not s.ops or s.ops[-1]['attempt_id']!=value['attempt_id']
            or s.ops[-1]['tool']!='place_on_support' or s.ops[-1]['status']!='completed'
            or s.ops[-1]['actual_after']['sim_time']!=s.d.time
            or len(s.ops)!=value.get('operation_number')):
        raise RuntimeError('unbound placement')
    state=query_state(s)
    start=monotonic_ns()
    err=None
    span=None
    try:
        bound=ends(runtime.receipts,cid)
        if bound is not None:
            span=measure(s.run,bound,grid=True)
        else:err='no_complete_pair'
    except (ArithmeticError,RuntimeError,KeyError,AttributeError,TypeError,ValueError,
            OSError,IndexError,cv2.error,np.linalg.LinAlgError,BadZipFile) as exc:
        err=type(exc).__name__
    if state!=query_state(s):
        raise RuntimeError('optical comparison changed state')
    runtime.emit('surface_span',cid=cid,attempt=value['attempt_id'],error=err,
                 attached=span is not None,elapsed_ns=monotonic_ns()-start)
    if span is None:return value
    runtime.receipts[cid]=dict(original,surface_span=span)
    return dict(value,surface_span=span)
