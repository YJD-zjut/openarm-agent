"""Project actual sampled preview hand geometry onto its source RGB.

Adapts existing harness01.preview35.project; uses compiled robot geometry,
not its old hardcoded pad sizes or fixed approach arrow. No scene geometry,
segmentation, environment labels, rendering, controller or physics integration.
"""
import hashlib,itertools
from pathlib import Path
from scipy.spatial.transform import Rotation
from copy import deepcopy
import cv2
import mujoco as mj
import numpy as np
from r01_shadow import Static
from harness01.preview35 import project
from r01_a11_guard import PAD


def vertices(m,g):
    if m.geom_type[g]==mj.mjtGeom.mjGEOM_BOX:
        return np.array(list(itertools.product((-1,1),repeat=3)),dtype=float)*m.geom_size[g]
    if m.geom_type[g]==mj.mjtGeom.mjGEOM_MESH:
        mesh=int(m.geom_dataid[g]);start=int(m.mesh_vertadr[mesh]);n=int(m.mesh_vertnum[mesh])
        return m.mesh_vert[start:start+n].copy()
    raise ValueError('unimplemented robot collision geometry')


def draw(xml,packet,record,joints,camera,*,source_snapshot):
    if camera not in ('agentview','robot0_eye_in_hand'):raise ValueError('unknown camera')
    if (record['state'],record['snapshot'])!=(source_snapshot['state_id'],source_snapshot['snapshot_id']):
        raise ValueError('preview/capture identity mismatch')
    pred=record['prediction'];path=np.asarray(joints,dtype=float)
    if (path.ndim!=2 or path.shape[1]!=7 or len(path)!=pred['samples'] or not np.isfinite(path).all()
            or not np.allclose(path[0],packet['arm_q'],atol=1e-12,rtol=0)):
        raise ValueError('path/source mismatch')
    raw=packet[camera]
    if raw.shape!=(384,384,3)or raw.dtype!=np.uint8:raise ValueError('unsupported source image')
    s=Static(xml);s.d.qpos[:7]=packet['arm_q'];s.d.qpos[7:9]=packet['jaw'];s.reset(s.d.qpos.copy())
    xyz,rot=s.fk(path[0])
    if (np.linalg.norm(xyz-packet['eef'])>.001 or
            (rot.inv()*Rotation.from_quat(packet['quat'])).magnitude()>.01):
        raise ValueError('source FK mismatch')
    # Same source hand aperture and last sampled IK pose. Never imply closure.
    if pred['end']is not None and pred['samples']==pred['expected']:
        xyz,rot=s.fk(path[-1])
        if np.linalg.norm(xyz-np.asarray(pred['target']['xyz']))>.001 or (rot.inv()*Rotation.from_quat(pred['target']['quat'])).magnitude()>.01:
            raise ValueError('complete preview target/path mismatch')
    s.d.qpos[:7]=path[-1];mj.mj_fwdPosition(s.m,s.d)
    out=raw.copy();geometry=[]
    for g in range(s.m.ngeom):
        if not s.m.body(int(s.m.geom_bodyid[g])).name.startswith('gripper0_'):
            continue
        if not(s.m.geom_contype[g]or s.m.geom_conaffinity[g]):continue
        local=vertices(s.m,g)
        world=s.d.geom_xpos[g]+local@s.d.geom_xmat[g].reshape(3,3).T
        try:
            uv=project(packet,camera,world)
            if not np.isfinite(uv).all()or np.abs(uv).max()>1e7:raise ValueError('unprojectable')
        except ValueError:
            geometry.append(dict(geom=int(g),projected=False,reason='outside projectable camera half-space'))
            continue
        color=(0,255,255)if g in PAD else (255,120,0)
        hull=cv2.convexHull(np.rint(uv).astype(np.int32))
        cv2.polylines(out,[hull],True,color,1,lineType=cv2.LINE_AA)
        geometry.append(dict(geom=int(g),projected=True,vertices_px=uv.tolist(),
            role='fingerpad'if g in PAD else 'hand collision geometry'))
    label='SAMPLED HAND PROJECTION - NOT ACTUAL / NOT CLEARANCE'
    cv2.putText(out,label,(3,12),cv2.FONT_HERSHEY_SIMPLEX,.28,(255,60,200),1,cv2.LINE_AA)
    def digest(a):return hashlib.sha256(str(a.shape).encode()+a.tobytes()).hexdigest()
    metadata=dict(ref=record['ref'],source_state_id=record['state'],source_snapshot_id=record['snapshot'],
        source_time_s=float(packet['time']),camera=camera,raw_pixel_sha256=digest(raw),output_pixel_sha256=digest(out),
        camera_calibration_sha256={k:digest(packet[camera+k])for k in('_K','_T')},
        target=deepcopy(pred['target']),sampled_pose_count=len(path),complete_prediction=bool(pred['end']is not None and pred['samples']==pred['expected']),
        geometry=geometry,source_jaw=packet['jaw'].tolist(),
        xml_sha256=hashlib.sha256(Path(xml).read_bytes()).hexdigest(),
        path_sha256=digest(path),
        scope='Derivative of source RGB and known robot collision model at last sampled IK pose, open/current jaw held. Not a new observation or executed hand pose. Projection has no occlusion test; hidden geometry can be drawn. IK samples are not guaranteed control path; no object identity, contact, grasp, safety or execution authorization.')
    return out,metadata
