"""Reproduce the no-motion evaluation on the station. No robot or ROS imports."""
from pathlib import Path
import json
import sys
import time
from types import SimpleNamespace
import cv2
import numpy as np
from scene_data import capture, replay
from openarm_mcp.scene_engine import SceneEngine
from openarm_mcp.grasp_preview import CameraCalibration

out = Path(sys.argv[1])
live = capture(out/'live')
old = replay('57dc8a0f6dd244f59c35898209c4842b')
samples = {s['snapshot_id']:s for s in (live,old)}
engine = SceneEngine(SimpleNamespace(get=samples.__getitem__), CameraCalibration())
report = {}


def save():
    (out/'measurements.json').write_text(json.dumps(report,indent=2,allow_nan=False))


def measure(key,snap,camera,description=None,previous=None):
    start = time.perf_counter()
    args = dict(snapshot_id=snap['snapshot_id'],camera=camera)
    v = engine.view(**args)
    item = report[key] = dict(source=v.source,valid_fraction=float(v.valid.mean()),
                              view_s=time.perf_counter()-start)
    if not description:
        save()
        return
    res = engine.call('segment',**args,description=description,same_object_as=previous)
    item['segmentation'] = res
    if not res['measurements']:
        save()
        return
    uid = res['measurements'][0]['measurement_id']
    item['object'] = engine.call('object',measurement_id=uid)
    bits,shape = engine.records[uid][1:]
    mask = np.unpackbits(bits,count=int(np.prod(shape))).reshape(shape)
    cv2.imwrite(str(out/(key+'_mask.png')),mask*255)
    if key=='chest':
        start=time.perf_counter()
        plane,height = v.support()
        item.update(support=plane,support_s=time.perf_counter()-start)
        proposal=engine.call('collision',measurement_id=uid,include_voxels=True)
        (out/'shadow.json').write_text(json.dumps(proposal,indent=2))
        np.savez_compressed(out/'cloud.npz',points=v.xyz[::3,::3].astype('f4'),
                            colors=v.image[::3,::3,::-1],mask=mask[::3,::3],height=height)
    save()
    print(key,item['object'].get('geometry',{}).get('visible_centroid_m'),flush=True)
    return uid


measure('wrist',live,'d435')
measure('chest',live,'d415','red block')
first=measure('history_chest',old,'d415','red block')
measure('history_wrist',old,'d435','red block',first)
measure('mouse',live,'d415','white computer mouse')
measure('laptop',live,'d415','black laptop')
