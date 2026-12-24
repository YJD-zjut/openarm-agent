"""Two-view optical-depth consistency, without object truth or action permissions."""
from pathlib import Path
import io
import json
import os
import sys
import numpy as np
from rua_r06m.view_chronology import sha


def frame(meta, camera, run, sid, sample_s, depth):
    f = meta['frames'][camera]
    comp = f['components']
    k = comp['intrinsics']
    if (meta['run_id'] != run or meta['snapshot_id'] != sid or
            f['camera_name'] != camera or f['revision'] != sid+camera or
            comp['depth_m'] != sid+camera+'.npy' or comp['image'] != sid+camera+'.png'
            or not comp['aligned'] or f['sim_time'] != sample_s or meta['sim_time'] != sample_s):
        raise ValueError('capture identity')
    if depth.shape != (k['height'], k['width']):
        raise ValueError('depth shape')
    T = np.asarray(f['T_base_optical'], dtype=float)
    K = np.array([[k['fx'],0,k['ppx']],[0,k['fy'],k['ppy']],[0,0,1]], dtype=float)
    if (not np.isfinite(K).all() or min(k['fx'],k['fy']) <= 0 or T.shape != (4,4)
            or not np.isfinite(T).all() or not np.allclose(T[3], [0,0,0,1])
            or not np.allclose(T[:3,:3].T @ T[:3,:3], np.eye(3))
            or not np.isclose(np.linalg.det(T[:3,:3]), 1)):
        raise ValueError('camera geometry')
    return K,T,depth


def compare(source, target, *, residual_map=False):
    K,T,z = source
    L,U,d = target
    h,w = d.shape
    y,x = np.nonzero(np.isfinite(z) & (z>0))
    a = np.linalg.solve(K,np.stack((x,y,np.ones_like(x)))) * z[y,x]
    rel = np.linalg.solve(U,T)
    b = rel[:3,:3] @ a + rel[:3,3:4]
    front = b[2]>0
    uv = L @ b[:,front]
    u,v = np.rint(uv[:2]/uv[2]).astype(np.int64)
    inside = (u>=0)&(u<w)&(v>=0)&(v<h)
    # Keep only the nearest projected sample per target pixel.
    buf = np.full(d.shape,np.inf)
    np.minimum.at(buf,(v[inside],u[inside]),uv[2,inside])
    valid = np.isfinite(buf)&np.isfinite(d)&(d>0)
    if residual_map:
        residual = np.full(d.shape, np.nan)
        residual[valid] = (buf[valid]-d[valid])*1000
        return residual
    diff = (buf[valid]-d[valid])*1000
    return dict(valid_source=len(x),behind=int((~front).sum()),
                out_of_view=int((~inside).sum()),projected=int(inside.sum()),
                unique_projected=int(np.isfinite(buf).sum()),common=len(diff),
                signed_mm=np.percentile(diff,[10,50,90]).tolist() if len(diff) else None,
                abs_mm=np.percentile(abs(diff),[50,90,99]).tolist() if len(diff) else None)


def paired(actual, alternative):
    """Same destination rays; the contributing source points can differ."""
    if actual.shape != alternative.shape:
        raise ValueError('target grid mismatch')
    x, y = np.isfinite(actual), np.isfinite(alternative)
    common = x & y
    a, b = np.abs(actual[common]), np.abs(alternative[common])
    def quantiles(v):
        return np.percentile(v, [10, 50, 90]).tolist() if v.size else None
    return dict(shared=int(common.sum()), actual_only=int((x & ~y).sum()),
                stale_only=int((y & ~x).sum()), neither=int((~x & ~y).sum()),
                actual_abs_mm=quantiles(a), stale_abs_mm=quantiles(b),
                stale_minus_actual_mm=quantiles(b-a),
                actual_closer=int((a < b).sum()), stale_closer=int((b < a).sum()),
                equal=int((a == b).sum()), shared_mask_sha256=sha(common.tobytes()))


def audit(root, manifest):
    hashes = {r.split('\t',2)[2]:r.split('\t')[0] for r in manifest.read_text().splitlines()}
    def blob(key):
        raw = (root/key).read_bytes()
        if sha(raw)!=hashes[key]:
            raise ValueError('changed original')
        return raw
    bodies = [json.loads(blob(k))['measurement'] for k in hashes if k.endswith('.body.json')]
    rows = []
    for body in sorted(bodies,key=lambda b:b['time_s']):
        sid = body['state_id']
        t = body['time_s']
        meta = json.loads(blob(sid+'.json'))
        a,b = [frame(meta,cam,root.name,sid,t,np.load(io.BytesIO(blob(sid+cam+'.npy')),
                                                    allow_pickle=False)) for cam in ('d415','d435')]
        if not rows:
            initial = b[1]
            for bad in (dict(meta,run_id='wrong'),dict(meta,snapshot_id='wrong'),dict(meta,sim_time=t+1)):
                try:
                    frame(bad,'d435',root.name,sid,t,b[2])
                except ValueError:
                    continue
                raise AssertionError('mismatched capture')
        stale = (b[0],initial,b[2])
        match = paired(compare(a,b,residual_map=True),compare(a,stale,residual_map=True))
        rows.append(dict(paired=match,sid=sid,sample_s=t,run=root.name,
                         wrist_shift_mm=float(np.linalg.norm(b[1][:3,3]-initial[:3,3])*1000),
                         chest_to_wrist=compare(a,b),wrist_to_chest=compare(b,a),
                         counterfactual_initial_wrist_pose=compare(a,(b[0],initial,b[2]))))
    return rows


if __name__=='__main__':
    k = np.eye(3)
    t = np.eye(4)
    z = np.array([[1.,2.,np.nan],[0.,4.,3.]])
    same = compare((k,t,z),(k,t,z))
    assert same['common']==4 and same['abs_mm']==[0.,0.,0.]
    assert compare((k,t,z),(k,t,z*.5))['signed_mm'][0]>0
    assert compare((k,t,z),(k,t,z*2))['signed_mm'][2]<0
    assert compare((k,t,z),(k,t,z*0))['common']==0
    shifted = t.copy()
    shifted[2,3] = 5
    assert compare((k,t,z),(k,shifted,z))['behind']==4
    out = Path(os.environ['R04_OUTPUT'])
    tiny = paired(np.array([[1.,np.nan,-5.,np.nan]]),np.array([[-2.,1.,np.nan,np.nan]]))
    assert (tiny['shared'],tiny['actual_only'],tiny['stale_only'],tiny['neither']) == (1,1,1,1)
    assert tiny['stale_minus_actual_mm'] == [1.]*3
    assert paired(np.array([np.nan]),np.array([0.]))['actual_abs_mm'] is None
    previous=json.loads((out/'prior.json').read_bytes())
    results=[]
    for i,p in enumerate(sys.argv[1:],1):
        rows=audit(Path(p),out/f'E0{i}.tsv')
        assert len(rows)==len(previous[i-1])
        for r,old in zip(rows,previous[i-1]):
            assert r['sid']==old['sid'] and r['run']==old['run']
            q=r['paired']
            assert q['shared']+q['actual_only']==old['chest_to_wrist']['common']
            assert q['shared']+q['stale_only']==old['counterfactual_initial_wrist_pose']['common']
            assert q['shared']==q['equal']+q['actual_closer']+q['stale_closer']
        assert rows[0]['paired']['equal']==rows[0]['paired']['shared']>0
        results.append(rows)
        for r in rows:
            print(i,round(r['sample_s'],3),round(r['wrist_shift_mm'],2),
                  [(r[key]['common'],r[key]['abs_mm']) for key in
                   ('chest_to_wrist','counterfactual_initial_wrist_pose')])
    (out/'result.json').write_text(json.dumps(results,indent=2))
