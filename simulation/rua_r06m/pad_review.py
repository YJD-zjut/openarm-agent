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
            row[key][name]=dict(gap_mm=1000*gap,segment=segment.tolist())
    rows.append(row)
assert len(rows)==24
summary={}
for t in (26,29):
    sub=[r for r in rows if r['turn']==t]
    def gap(r,k):
        return min(x['gap_mm'] for x in r[k].values())
    summary[t]=dict(n=len(sub),carry_negative=sum(gap(r,'carry')<0 for r in sub),
                    lower_negative=sum(gap(r,'lower')<0 for r in sub),
                    lower_min_mm=min(gap(r,'lower') for r in sub),
                    lower_max_mm=max(gap(r,'lower') for r in sub))
print(summary)
Path('result.json').write_text(json.dumps(dict(run=root.name,angle_sha=hashlib.sha256(raw).hexdigest(),
    version=mj.__version__,summary=summary,rows=rows,
    scope='Signed pad-table distances at fixed measured finger opening, nominal endpoints only. No payload reconstruction, sweep, physical contact, failure threshold or execution permission.'),indent=2))

