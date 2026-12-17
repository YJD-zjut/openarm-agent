"""Offline model equivalence audit of two actual runs; no integration."""
from pathlib import Path
import hashlib,json
import mujoco as mj
import numpy as np
runs=['6a10197a05864eab94f8dd0a4590f0c0','5ea0ab19634d4fcf8cc45fe383fcaa34']
blobs=[(Path('runs')/r/'actual.xml').read_bytes() for r in runs]
assert blobs[0]==blobs[1]
m=mj.MjModel.from_xml_string(blobs[0].decode())
assert m.nu==9 and m.opt.timestep==.002
assert [m.body(i).name for i in [1,19,21]]==['floor','ketchup_1_main','bbq_sauce_1_main']
assert [m.actuator(i).name for i in [7,8]]==['gripper0_gripper_finger_joint1','gripper0_gripper_finger_joint2']
starts=[]
for r in runs:
 record=json.loads((Path('runs')/r/'evaluation/trace.jsonl').read_text().splitlines()[9]);starts.append(record['state'])
a,b=map(np.array,starts)
print(json.dumps(dict(xml_sha256=hashlib.sha256(blobs[0]).hexdigest(),xml_equal=True,nu=m.nu,nq=m.nq,robot_reset_qpos_max_delta=float(abs(a[1:10]-b[1:10]).max()),target_reset_xyz_delta_m=(b[10:13]-a[10:13]).tolist(),scope='same compiled input XML and checked IDs; no general safety claim'),indent=2))
