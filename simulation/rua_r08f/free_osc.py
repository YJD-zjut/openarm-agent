"""Isolated empty-hand nominal trajectory. No world, policy, writer or protection.

Only the pinned robot/installation from the original model is instantiated.
Velocity is the measured arm + jaw slice only. An open jaw drive is a hypothesis,
not an inference about grasp, payload or scene. Never authorize from this.
"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation
from r02_motion_criteria import reached
from r01_a11_guard import reserve
from rua_r05.direction import directed_translation
from servo13 import Servo

PIN = Path(__file__).resolve().parents[1]/'r01_first_xml.sha256'


@lru_cache(maxsize=1)
def body(raw):
    if sha256(raw).hexdigest() != PIN.read_text().strip():
        raise ValueError('pin mismatch')
    scene = ET.fromstring(raw)
    arm = scene.find('.//body[@name="robot0_base"]')
    meshes = set()
    for node in arm.iter():
        if node.get('mesh'):
            meshes.add(node.get('mesh'))
        node.attrib.pop('material', None)
    root = ET.Element('mujoco')
    for tag in ('compiler', 'option'):
        root.append(scene.find(tag))
    assets = ET.SubElement(root, 'asset')
    for mesh in scene.findall('asset/mesh'):
        if mesh.get('name') in meshes:
            assets.append(mesh)
    ET.SubElement(root, 'worldbody').append(arm)
    root.append(scene.find('actuator'))
    m = mj.MjModel.from_xml_string(ET.tostring(root, encoding='unicode'))
    if ((m.nq, m.nv, m.nu, m.opt.timestep) != (9, 9, 9, .002) or
            any(not m.body(i).name.startswith(('robot0_', 'gripper0_', 'mount0_'))
                for i in range(1, m.nbody))):
        raise ValueError('unrecognized robot profile')
    return m


def free(raw, q, velocity, eef, quat, target):
    from r01_b3 import backend, MjSim
    from robosuite.models.robots.manipulators.panda_robot import Panda
    # Validate commands without adding an alternative execution interface.
    q, velocity, x, a, xyz, w = arrays = tuple(
        np.asarray(r, dtype=float) for r in (q, velocity, eef, quat, target['xyz'], target['quat']))
    if (any(arr.shape!=(n,) or not np.isfinite(arr).all()
            for arr,n in zip(arrays,(9,9,3,4,3,4))) or
            set(target)-{'xyz','quat','motion_criteria'}):
        raise ValueError('unsupported free-space input')
    m = body(raw)
    sim = MjSim(m)
    sim.data.qpos[:]=q
    sim.data.qvel[:]=velocity
    sim.forward()
    ctrl = backend(sim,'OSC_POSE')
    ctrl.update_initial_joints(Panda.init_qpos.fget(None))
    # The controller regulates the grip site. The outer loop actually reads
    # orientation from the right hand (robosuite SingleArm), not from the site.
    rot=Rotation.from_quat(w)
    pose=Rotation.from_quat(a)
    servo=Servo({})
    criteria=SimpleNamespace(motion_criteria=target.get('motion_criteria'))
    xyz_path=[]
    joints=[q.copy()]
    controls=[]
    jaw=np.array([m.actuator_ctrlrange[7,1],m.actuator_ctrlrange[8,0]])
    tcp=sim.model.site_name2id('gripper0_grip_site')
    wrist=sim.model.body_name2id('robot0_right_hand')
    for _ in range(reserve(target)):  # panda11's existing segment, no new robot budget
        delta=xyz-x
        err=(rot*pose.inv()).as_rotvec()
        if reached(delta,err,criteria):
            break
        _,u=servo.propose(delta)
        action=np.r_[directed_translation(delta,u),np.clip(err*3.5,-.35,.35)]
        controls.append(action)
        for sub in range(25):
            sim.forward()
            xyz_path.append(sim.data.site_xpos[tcp].copy())
            if not sub:
                ctrl.set_goal(action)
            sim.data.ctrl[:7]=ctrl.clip_torques(ctrl.run_controller())
            sim.data.ctrl[7:]=jaw
            sim.step()
        joints.append(sim.data.qpos.copy())
        x=sim.data.site_xpos[tcp].copy()
        pose=Rotation.from_quat(np.roll(sim.data.body_xquat[wrist],-1))
    sim.forward()
    xyz_path.append(sim.data.site_xpos[tcp].copy())
    if not (np.isfinite(xyz_path).all() and np.isfinite(joints).all()):
        raise ValueError('nonfinite scratch trajectory')
    return dict(q=np.asarray(joints),xyz=np.asarray(xyz_path),control=np.asarray(controls),
                converged=reached(xyz-x,(rot*pose.inv()).as_rotvec(),criteria))


def robot(raw, q):
    """Only the known robot. Derive the current arm mask before moving it."""
    m=body(raw)
    s=SimpleNamespace(m=m,d=mj.MjData(m),robot=set(range(1,m.nbody)))
    s.d.qpos[:]=q
    mj.mj_fwdPosition(m,s.d)
    return s


def cloud_tree(s, packet, centered=True, *, views_out=None):
    from scipy.spatial import cKDTree
    from r03g2_sweep import pixel_clouds
    from r03_plan import visible_clouds
    views=(pixel_clouds if centered else visible_clouds)(s,packet)
    if not all(len(v) and np.isfinite(v).all() for v in views.values()):
        raise ValueError('incomplete visible geometry')
    if views_out is not None:views_out.update(views)
    return cKDTree(np.vstack(list(views.values())))


def sweep(s, tree, path):
    """Consecutive convex sweeps, not sums of overlapping per-frame pixels."""
    from r03g_delegate import geometry
    from r03g2_sweep import sweep_links
    names={str(i):s.m.geom(i).name for i in range(s.m.ngeom)}
    fingers=[(g,n,b) for g,n,b in geometry(s) if names[str(g)].startswith('gripper0_finger')]
    if len(fingers)!=4:
        raise ValueError('unsupported hand')
    prior={}
    overlap=[]
    for k,j in enumerate(path):
        s.d.qpos[:]=j
        mj.mj_fwdPosition(s.m,s.d)
        counts,prior=sweep_links(tree,s.m,s.d,fingers,prior)
        if counts:
            overlap.append(dict(end_index=k,points={names[g]:n for g,n in counts.items()}))
    return overlap


def visible(packet):
    """Do not forward any unmeasured object state to the forecast."""
    fields=['arm_q','jaw','eef','quat']+[c+suffix for c in
             ('agentview','robot0_eye_in_hand') for suffix in ('','_z','_K','_T')]
    data={k:np.array(packet[k],copy=True) for k in fields}
    data['dq']=np.array(packet['measured_qvel'][:9],copy=True)
    for c in ('agentview','robot0_eye_in_hand'):
        z,k,t=(data[c+suffix] for suffix in ('_z','_K','_T'))
        if (z.shape!=(384,384) or k.shape!=(3,3) or t.shape!=(4,4)
                or not np.isfinite(k).all() or not np.isfinite(t).all()
                or min(k[0,0],k[1,1])<=0 or not ((z>0)&np.isfinite(z)).any()):
            raise ValueError('invalid calibration or depth')
    return data
