"""Privileged offline diagnosis only. Never import in an actor."""
import json,sys
from pathlib import Path
from hashlib import sha256
import numpy as np
import mujoco
from scipy.spatial.transform import Rotation
root=Path(sys.argv[1])
events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).open()))
rows=list(map(json.loads,(root/'evaluation/a11.jsonl').open()))
last=json.loads((root/'control/audit.jsonl').read_bytes().splitlines()[-1])
key=last['receipt']['execution']
first=next(r for r in rows if r['key'][0]==key and r['index']==last['receipt']['first']['sample'])
start=next(r for r in reversed(rows) if r['key'][0]!=key and r['terminal'])
model=mujoco.MjModel.from_xml_path(str(root/'actual.xml'))
def bounds(row,b):
    obj=row['objects'][str(b)]
    q=obj['quat']
    rot=Rotation.from_quat([*q[1:],q[0]]).as_matrix()
    g=next(i for i in range(model.ngeom) if model.geom_bodyid[i]==b and model.geom_contype[i])
    extent=np.abs(rot)@model.geom_size[g]
    center=np.asarray(obj['xyz'])
    return np.asarray([center-extent,center+extent])
out=[]
for name,r in [('before_lower',start),('first_contact',first)]:
    a,b=bounds(r,19),bounds(r,21)
    overlap=np.minimum(a[1],b[1])-np.maximum(a[0],b[0])
    out.append(dict(stage=name,time=r['time'],bounds_m={'19':a.tolist(),'21':b.tolist()},
                    projected_overlap_m=overlap.tolist(),blue_bottom_minus_yellow_top_m=float(b[0,2]-a[1,2])))
pairs=[p for p in first['pairs'] if set(p[2:4])=={19,21}]
assert pairs and last['receipt']['first']['reason']=='payload collision'
wire=(root/'55.wire').read_bytes()
assert sha256(wire).hexdigest()==next(e['wire'] for e in events if e['kind']=='preflight' and e['turn']==55)
assert all('Historical capture, not current.' in m['content'][0]['text'] for m in json.loads(wire)['messages'] if type(m['content'])==list)
print(json.dumps(dict(receipt=last['receipt'],lower=last['cmd'],states=out,first_pairs=pairs,
    scope='Privileged static AABB diagnosis; overlap is not collision proof. First contact is independently observed in raw physical pairs.',
    wire55_sha256=sha256(wire).hexdigest()),indent=2))
