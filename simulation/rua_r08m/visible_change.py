"""Paired RGB-D measurements, not object tracks, grasp verdicts or authorizations.

The reader receives immutable measured data only. It works across camera motion
in a common, fixed base. No simulation object, command, identity mask or
evaluation state is passed to it.
"""
from dataclasses import dataclass
import hashlib
from time import monotonic_ns

import numpy as np


def frozen(a):
    x = np.ascontiguousarray(a)
    if x.dtype.hasobject:
        raise ValueError('numeric_measurement_required')
    return np.frombuffer(x.tobytes(), dtype=x.dtype).reshape(x.shape)


@dataclass(frozen=True)
class Sample:
    run: str
    body: str
    frame: str
    sid: str
    camera: str
    ts: float
    operation: int
    K: np.ndarray
    T: np.ndarray
    rgb: np.ndarray
    depth: np.ndarray
    regions: tuple
    digest: str


def pin(run, operation, obs, members=()):
    """Copy native sensor data and the members of already exposed patches."""
    i = obs.identity
    body = obs.body
    src = obs.view.source
    if (not run or not i.snapshot_id or i.snapshot_id != i.state_id or
            (i.state_id, i.time_s) != (body['state_id'], body['time_s']) or
            (i.snapshot_id, i.camera, i.frame, i.source) !=
            (src['snapshot_id'], src['camera'], src['frame'], src['source']) or
            src['units'] != 'm' or i.frame != 'base' or not np.isfinite(i.time_s) or
            type(operation) is not int or operation < 0):
        raise ValueError('unpaired_sensor')
    T, K = frozen(src['T_base_camera']), frozen(obs.K)
    if (K.shape != (3, 3) or T.shape != (4, 4) or
            not np.isfinite(K).all() or min(K[0,0], K[1,1]) <= 0 or
            not np.isfinite(T).all() or
            not np.allclose(T[:3,:3].T @ T[:3,:3], np.eye(3)) or
            np.linalg.det(T[:3,:3]) <= 0 or not np.allclose(T[3], [0,0,0,1])):
        raise ValueError('calibration')
    depth, rgb = frozen(obs.view.depth), frozen(obs.rgb)
    if depth.ndim != 2 or rgb.shape != depth.shape+(3,):
        raise ValueError('shape')
    regions = []
    for y,x in members:
        if (y.ndim != 1 or x.shape != y.shape or
                not np.all((x>=0)&(x<depth.shape[1])&(y>=0)&(y<depth.shape[0]))):
            raise ValueError('region_bounds')
        valid = obs.view.valid[y,x] & np.isfinite(obs.view.xyz[y,x]).all(axis=1)
        regions.append((len(x), frozen(obs.view.xyz[y,x][valid]), frozen(rgb[y,x][valid])))
    sha = hashlib.sha256()
    for a in (K, T, rgb, depth):
        sha.update(a)
    return Sample(run, i.source, i.frame, i.snapshot_id, i.camera, i.time_s,
                  operation, K, T, rgb, depth, tuple(regions), sha.hexdigest())


def bundle(s):
    sid = s.snap
    out = tuple(pin(s.run.name, len(s.ops), s.cameras_by_id[sid,cam], s.members[cam])
                for cam in s.frames)
    if not out or any((a.sid, a.camera, a.ts) != (sid, c, float(s.d.time))
                      for c,a in zip(s.frames,out,strict=True)):
        raise ValueError('different_capture')
    return out


def rays(points, dest):
    """Match Observation.project_evidence conventions across two exposure times."""
    h,w = dest.depth.shape
    cam = (points-dest.T[:3,3]) @ dest.T[:3,:3]
    front = np.flatnonzero(cam[:,2] > 0)
    uv = (cam[front] @ dest.K.T)[:,:2] / cam[front,2,None]
    inside = ((uv[:,0]>=-.5)&(uv[:,0]<w-.5)&(uv[:,1]>=-.5)&(uv[:,1]<h-.5))
    x,y = np.floor(uv[inside]+.5).astype(np.int64).T
    ids = front[inside]
    # Occluded source samples may project onto the same ray. Use only the
    # nearest old surface per destination pixel and report that denominator.
    order = np.argsort(cam[ids,2], kind='stable')
    _,index = np.unique((w*y + x)[order],return_index=True)
    pos = order[index]
    depth = dest.depth[y[pos],x[pos]]
    valid = np.isfinite(depth) & (depth > 0)
    used = pos[valid]
    return (len(ids),len(pos),ids[used],x[used],y[used],
            depth[valid]-cam[ids[used],2])


def residual(region, dest):
    count, xyz, rgb = region
    inside, unique, ids, u,v, dz = rays(xyz, dest)
    out = dict(projected=inside, rays=unique, valid=len(ids))
    if len(ids):
        delta = np.abs(rgb[ids].astype(float) - dest.rgb[v,u]).mean(axis=1)
        out.update(dz_mm=np.round(np.quantile(1000*dz,[.1,.5,.9]),2).tolist(),
                   median_rgb_mae=round(float(np.median(delta)),1))
    return out


def header(frames):
    f = frames[0]
    if (not f.run or not f.sid or not f.body or f.frame != 'base' or
            len({x.camera for x in frames}) != len(frames) or
            any((x.run,x.body,x.frame,x.sid,x.ts,x.operation) !=
                (f.run,f.body,f.frame,f.sid,f.ts,f.operation) for x in frames)):
        raise ValueError('split_exposure')
    return dict(run=f.run,body=f.body,frame=f.frame,sid=f.sid,sim_s=f.ts,op=f.operation,
                sha={x.camera:x.digest for x in frames})


def compare(source, dest):
    started = monotonic_ns()
    a,b = header(source),header(dest)
    if (any(a[k]!=b[k] for k in ('run','body','frame')) or
            a['sid']==b['sid'] or b['sim_s']<a['sim_s'] or b['op']<a['op']):
        raise ValueError('unrelated_or_reversed')
    data = []
    for old in source:
        for i,region in enumerate(old.regions):
            row = dict(source_camera=old.camera,index=i,pixels=region[0],
                       source_valid=len(region[1]))
            data.append(dict(row,views={new.camera:residual(region,new) for new in dest}))
    return dict(source=a,dest=b,regions=data,start_ns=started,ready_ns=monotonic_ns())


def compact(record):
    """Small read-side projection. Keep the exact counts and both hashes on disk."""
    a,b = record['source'],record['dest']
    return dict(from_snapshot=a['sid'], to_snapshot=b['sid'], sim_s=[a['sim_s'], b['sim_s']],
                old_surfaces=[dict(source=[r['source_camera'],r['index'],r['source_valid']],
                    views={k:([v['valid'], *v['dz_mm'], v['median_rgb_mae']] if v['valid']
                              else [0]) for k,v in r['views'].items()})
                    for r in record['regions']],
                interpretation='Prior camera/index/native pixels projected as stationary in base. '
                'Per view: valid distinct rays; depth minus expected mm p10/50/90; median RGB MAE. '
                'Negative may be occlusion, positive may be farther. Zero rays unknown. '
                'No identity, free-space or execution verdict.')
