"""Independent projection of raw stream packets; no simulator or inference imports."""
import os,sys,json,tarfile,io
from pathlib import Path
from hashlib import sha256
import numpy as np
import cv2
from scipy.spatial.transform import Rotation

out=Path(os.environ['R04_OUTPUT'])
portable=len(sys.argv)>1
base=Path(sys.argv[1]) if portable else out.parent
job=base/'M05-R06MOVEREAD1'
def read(p):return json.loads(p.read_bytes())
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def digest(p):return sha256(p.read_bytes()).hexdigest()
run=(job/'run').read_text()
root=out/'review' if portable else Path('runs')/run
if portable:
    hashes=read(base/'I01-R06MVERIFY1'/'sha.json')
    with tarfile.open(base/'review.tar.xz','r|xz') as a:
        for m in a:
            assert m.isfile() and m.name in hashes and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
            raw=a.extractfile(m).read()
            assert sha256(raw).hexdigest()==hashes[m.name]
            path=root/m.name
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as f:f.write(raw)
else:
    hashes={str(p.relative_to(root)):digest(p) for p in root.rglob('*') if p.is_file()}
    (out/'sha.json').write_text(json.dumps(hashes,indent=2))
frames=lines(root/'stream.jsonl')
assert all(f['run']==run and f['revision']==i for i,f in enumerate(frames,1))
act,=[t for t in lines(job/'tools.jsonl') if t['name']=='execute_grasp_attempt']
folder=root/'local-semantic-regions'
calls=lines(folder/'queries.jsonl')
packets=lines(job/'packets.jsonl')
records=read(job/'records.json')
assert not read(job/'professional-release.json')['worker_same_birth_alive']
assert len(set(r['request_id'] for r in records))==len(records)
keep=[root/'stream.jsonl',folder/'queries.jsonl',root/'physics.npz',root/'contacts.json']
rows=[]
for i,(p,(idx,end),call,record) in enumerate(zip(packets,lines(job/'saved.jsonl'),calls,records,strict=True),1):
    s=p['source']
    q=s['query_id']
    assert p['cursor']==idx==i and q==call['query_id'] and p['run']==run
    b=call['backend']
    f=frames[s['archive']['revision']-1]
    meta=read(folder/(q+'.json'))
    assert s['state_id']==b['source']['snapshot_id']==f['state_id']
    assert meta['backend']==b and record['delivered'] and record['request_id']==b['client_request_id']
    assert s['capture_ns']==f['captured_ns'] and s['published_ns']==f['published_ns']
    assert s['capture_ns']<=s['published_ns']<=call['start_ns']<=record['start_ns']<=record['end_ns']<=call['end_ns']<=s['available_ns']<=p['read_ns']<=p['prepared_ns']<=end
    inside=act['start']<s['capture_ns']<end<act['end']
    later=[e for e in frames if end<e['captured_ns']<act['end']]
    source=root/'stream'/f['file']
    prob=folder/(q+'.npz')
    keep.append(folder/(q+'.json'))
    if i in (2,10,17):keep.extend([source,prob])
    checked=not portable or i in (2,10,17)
    errors=[]
    if checked:
        assert digest(prob)==meta['probability_sha256'] and 'sha256:'+digest(source)==f['evidence']
        with np.load(source,allow_pickle=False) as a:
            z,K,T=a['z'],a['K'],a['T']
            assert sha256(cv2.imencode('.png',a['rgb'][:,:,::-1])[1].tobytes()).hexdigest()==b['image_sha256']
        with np.load(prob,allow_pickle=False) as a:
            count,labels=cv2.connectedComponents((a['probability']>=meta['threshold']).astype('uint8'),connectivity=8)
        assert count-1==len(p['regions'])==s['components']
        for label,r in enumerate(p['regions'],1):
            assert r['label']==label and r['region_id']==q+':'+str(label)
            y,x=np.where((labels==label)&np.isfinite(z)&(z>0))
            assert len(x)==r['valid_depth_pixels']
            if not len(x):continue
            rays=np.linalg.solve(K,np.stack([x,y,np.ones_like(x)]))
            xyz=T[:3,:3]@(rays*z[y,x])+T[:3,3:4]
            center=np.median(xyz,axis=1)
            offset=Rotation.from_quat(f['quat_xyzw']).inv().apply(center-f['tcp_m'])
            v=r['capture_relative']
            errors.append(float(max(np.linalg.norm(center-v['visible_median_base_m']),np.linalg.norm(offset-v['offset_from_capture_tcp_local_m']))))
    rows.append(dict(index=i,inside=inside,remaining=len(set(t['time_s'] for t in later)),
        delay_s=(end-s['capture_ns'])/1e9,components=len(p['regions']),checked=checked,errors_m=errors))
report=dict(run=run,inside=sum(r['inside'] for r in rows),subsequent=sum(r['inside'] and r['remaining']>0 for r in rows),
        checked=sum(r['checked'] for r in rows),components=sum(len(r['errors_m']) for r in rows),
        max_error_m=max(e for r in rows for e in r['errors_m']),rows=rows)
print({k:v for k,v in report.items() if k!='rows'},flush=True)
(out/'result.json').write_text(json.dumps(report,indent=2))
if not portable:
    with tarfile.open(out/'review.tar.xz','x:xz',preset=2) as a:
        for path in keep:a.add(path,arcname=str(path.relative_to(root)),recursive=False)
