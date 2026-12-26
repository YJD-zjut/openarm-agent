"""Offline displacement check only. No runtime code imports this file."""
from pathlib import Path
import os,json,tarfile
from hashlib import sha256
import numpy as np
from scipy.spatial.transform import Rotation
out=Path(os.environ['R04_OUTPUT'])
job=out.parent/'M05-R06CTX1'
def read(path):return json.loads(path.read_bytes())
def lines(path):return list(map(json.loads,path.read_bytes().splitlines()))
r=read(job/'result.json')
root=Path('runs')/r['run']
watch=r['watch']
frames=lines(root/'stream.jsonl')
contexts=lines(root/(watch+'.context.jsonl'))
calls=lines(root/'local-semantic-regions/queries.jsonl')
ops=lines(job/'tools.jsonl')
move,=[t for t in ops if t['name']=='execute_grasp_attempt']
readbacks=[]
for n in (6,13):
    m,=[m for m in read(root/f'{n}.request.json')['messages'] if m.get('tool_call_id')=='fix-'+str(n-1)]
    chunk=json.loads(m['content'])
    readbacks+=chunk['motion_context']['rows']
assert readbacks==contexts and len(calls)==len(contexts)
assert all(x['name']!='read_region_watch' or x['start']>move['end'] for x in ops)
addr=read(root/'layout.json')['block0']
with np.load(root/'physics.npz') as p:
    poses={t:q[addr:addr+7] for t,q in zip(p['time'],p['qpos'],strict=True)}
w=read(root/'window.json')
assert w['T1']==w['T0'][-1] and w['T1']['t']==frames[-1]['time_s']
poses[w['T1']['t']]=np.array(w['T1']['qpos'][addr:addr+7])
def rotation(p):return Rotation.from_quat(np.roll(p[3:],-1))
def transport(a,b,x):return b[:3]+(rotation(b)*rotation(a).inv()).apply(x-a[:3])
def body(e):return np.r_[e['tcp_m'],np.roll(e['quat_xyzw'],1)]
report=[]
for i,(c,k) in enumerate(zip(contexts,calls,strict=True),1):
    a,b=[frames[n-1] for n in (c['source']['revision'],c['basis_revision'])]
    assert c['cursor']==i and a['state_id']==c['capture_state'] and b['state_id']==c['basis_state']
    assert a['reference']==b['reference']==c['source']['reference'] and a['camera']==b['camera']
    assert a['time_s']<=b['time_s'] and b['published_ns']<=c['as_of_ns']
    assert k['query_id']==c['query_id'] and c['held'] is c['current_pose'] is None
    p,q=[poses[e['time_s']] for e in (a,b)]
    errors=[]
    for est in c['estimates']:
        if est['static_base_m'] is None:continue
        x=np.array(est['static_base_m'])
        y=np.array(est['rigid_hand_base_m'])
        assert np.allclose(y,transport(body(a),body(b),x),atol=1e-12,rtol=0)
        z=transport(p,q,x)
        errors.append(dict(region=est['region_id'],static_mm=float(np.linalg.norm(z-x)*1000),
                           hand_mm=float(np.linalg.norm(z-y)*1000)))
    report.append(dict(i=i,t=a['time_s'],basis=b['time_s'],contacts=b['contacts'],
        inside=move['start']<a['captured_ns']<=c['as_of_ns']<move['end'],
        cube_translation_mm=float(np.linalg.norm(p[:3]-q[:3])*1000),conditional_errors=errors))
    print(i,round(a['time_s'],3),round(b['time_s'],3),int(all(b['contacts'].values())),
          round(report[-1]['cube_translation_mm'],3),[(round(e['static_mm'],3),round(e['hand_mm'],3)) for e in errors])
(out/'result.json').write_text(json.dumps(report,indent=2))
(out/'sha.json').write_text(json.dumps({str(f.relative_to(root)):sha256(f.read_bytes()).hexdigest()
        for f in sorted(root.rglob('*')) if f.is_file()},indent=2))
with tarfile.open(out/'review.tar.xz','x:xz',preset=2) as tar:
    for p in root.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(root)
        if (len(rel.parts)==1 and (p.suffix in ('.json','.jsonl') or p.name=='physics.npz')
                or p.name=='queries.jsonl'):
            tar.add(p,arcname=str(rel),recursive=False)
