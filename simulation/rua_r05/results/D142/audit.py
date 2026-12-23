"""Offline diagnostic color regions. Developer-selected thresholds are not Agent masks."""
import json,sys
from pathlib import Path
import numpy as np
from rua_r05.observed_sweep import points,intervals
root=Path(sys.argv[1])
with np.load(root/'r05-frame-225.npz') as z:packet=dict(z)
assert int(packet['step'])==225
rows=[]
for camera in ('agentview','robot0_eye_in_hand'):
    rgb=packet[camera].astype(float)
    r,g,b=np.moveaxis(rgb,-1,0)
    # Frozen diagnostic rules, not semantic truth or online segmentation.
    blue=(b>40)&(b>r*1.8)&(b>g*1.8)
    yellow=(r>60)&(g>50)&(b<r*.5)&(b<g*.5)
    a,e=points(packet,camera,blue),points(packet,camera,yellow)
    out=dict(camera=camera,counts=[len(a),len(e)])
    if len(a) and len(e):
        delta=np.array([.1006,.002,.02])-packet['eef']
        out.update(delta_world_m=delta.tolist(),**intervals(a,e,delta))
    else:out['status']='region unseen or unselected'
    rows.append(out)
print(json.dumps(dict(source='r05-frame-225.npz',step=225,time=float(packet['time']),rows=rows,
 scope='Developer color-region diagnostic on actual captured RGB-D; no XML/object pose input. Frame was not delivered to original actor. Color threshold may include wrong objects, and surfaces are incomplete.'),indent=2))
