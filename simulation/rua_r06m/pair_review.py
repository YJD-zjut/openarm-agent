"""Counterfactual geometry only. Never dispatch or treat a missing collision as clearance."""
from pathlib import Path
import json, hashlib, sys
import numpy as np
import mujoco as mj
from plan import PADS, fk
from model import make


root=Path(sys.argv[1])
raw=Path(sys.argv[2]).read_bytes()
source=json.loads(raw)
assert source['run']==root.name
for name,digest in source['sha'].items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
m=make(json.loads((root/'config.json').read_bytes()))
d=mj.MjData(m)
table=m.geom('front_table').id
pads={name:m.geom(name).id for name in PADS}
assert m.geom_type[table]==mj.mjtGeom.mjGEOM_BOX
rows=[]
for a in source['rows']:
    if not a.get('lower'):
        continue
    r=json.loads(json.loads((root/f"{a['turn']}.request.json").read_bytes())['messages'][-1]['content'])
    body=json.loads((root/(r['observation_before']+'.body.json')).read_bytes())['measurement']
    for name,v in zip(body['joints']['name'],body['joints']['position'],strict=True):
        d.qpos[m.joint(name).qposadr[0]]=v
    mj.mj_forward(m,d)
    assert np.max(np.abs(fk(d)-np.array(r['body']['start_tcp'])))<1e-8
    row=dict(turn=a['turn'],yaw=a['yaw'],tilt=a['tilt'])
    for key in ('carry','lower'):
        d.qpos[9:16]=a[key]['q']
        mj.mj_forward(m,d)
        row[key]={}
        for name,idx in sorted(pads.items()):
            segment=np.zeros(6)
            gap=mj.mj_geomDistance(m,d,idx,table,1.0,segment)
            assert np.isfinite(gap) and gap<1.0
            distances=[float(c.dist)*1000 for c in d.contact if set(c.geom)=={idx,table}]
            normal=d.geom_xmat[table].reshape(3,3)[:,2]
            delta=d.geom_xpos[idx]-d.geom_xpos[table]
            center=float(delta@normal-m.geom_size[table,2])
            kind=int(m.geom_type[idx])
            if kind==mj.mjtGeom.mjGEOM_BOX:
                radius=float(np.abs(normal@d.geom_xmat[idx].reshape(3,3))@m.geom_size[idx])
                plane=1000*(center-radius)
            elif kind==mj.mjtGeom.mjGEOM_MESH:
                mesh=m.geom_dataid[idx]
                start=m.mesh_vertadr[mesh]
                verts=m.mesh_vert[start:start+m.mesh_vertnum[mesh]]
                plane=1000*(center+float(np.min(verts@d.geom_xmat[idx].reshape(3,3).T@normal)))
            else:
                plane=None
            row[key][name]=dict(gap_mm=1000*gap,contacts_mm=distances,geom_type=kind,
                                top_plane_mm=plane)
    rows.append(row)
assert len(rows)==24
summary={}
for t in (26,29):
    sub=[r for r in rows if r['turn']==t]
    def low(r):
        return list(r['lower'].values())
    zero=[r for r in sub if any(x['gap_mm']==0 for x in low(r))]
    def penetrates(r):
        return any(v<0 for x in low(r) for v in x['contacts_mm'])
    summary[t]=dict(n=len(sub),zero=len(zero),negative_contact=sum(map(penetrates,sub)),
                    zero_with_negative_contact=sum(map(penetrates,zero)),
                    deepest_mm=min((v for r in sub for x in low(r) for v in x['contacts_mm']),default=None),
                    plane_negative=sum(any(x['top_plane_mm'] is not None and x['top_plane_mm']<0 for x in low(r)) for r in sub))
print(summary)
Path('result.json').write_text(json.dumps(dict(run=root.name,angle_sha=hashlib.sha256(raw).hexdigest(),
    version=mj.__version__,summary=summary,rows=rows,
    scope='Static native contact distances vs pair query and infinite top plane. No physical execution, payload, sweep, or safety ruling.'),indent=2))

