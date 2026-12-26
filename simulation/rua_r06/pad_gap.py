"""Independent diagnostic only. Strict positive lower bound rules out pad contact at a sample."""
import json
from pathlib import Path
import sys
import mujoco
import numpy as np
from scipy.spatial.transform import Rotation
from r01_a11_guard import PAD
from rua_r06.reconcile import check,lines
from rua_r06.attempts import audit


def lower(pads,xyz,quat,half,radius):
    # Enclose each pad by a sphere, project centres onto the solid oriented box.
    local=Rotation.from_quat(np.roll(quat,-1)).inv().apply(np.asarray(pads)-xyz)
    return np.linalg.norm(np.maximum(abs(local)-half,0),axis=1)-radius


def measure(root):
    model=mujoco.MjModel.from_xml_path(str(root/'actual.xml'))
    geoms=np.flatnonzero((model.geom_bodyid==19)&((model.geom_contype!=0)|(model.geom_conaffinity!=0)))
    check(len(geoms)>0 and all(model.geom_type[i]==mujoco.mjtGeom.mjGEOM_BOX for i in [*geoms,*PAD]),'shape')
    half=model.geom_size[geoms[0]]
    check(all(np.array_equal(model.geom_size[g],half) and not model.geom_pos[g].any()
              and np.array_equal(model.geom_quat[g],[1,0,0,0]) for g in geoms),'not coincident')
    radius=np.linalg.norm(model.geom_size[list(PAD)],axis=1)
    samples=lines(root/'evaluation/a11.jsonl')
    result=[]
    for a in audit(root)['attempts']:
        rows=[x for x in samples if x['key'][0]==a['execution']]
        check(len(rows)==a['samples'] and a['body']==19,'scope')
        def gap(x):
            obj=x['objects']['19']
            return lower(x['pads'],obj['xyz'],obj['quat'],half,radius)
        result.append(dict(execution=a['execution'],tcp_start_z_mm=1000*a['tcp_start'][2],
                           min_pad_lower_mm=np.min([gap(x) for x in rows],axis=0)*1000,
                           samples=len(rows),finger_target_samples=a['target_contact_samples']))
        result[-1]['min_pad_lower_mm']=result[-1]['min_pad_lower_mm'].tolist()
    return dict(run=root.name,attempts=result)


if __name__=='__main__':
    print(json.dumps([measure(Path(x)) for x in sys.argv[1:]],indent=2))
