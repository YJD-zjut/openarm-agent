"""Privileged static diagnosis of the original fixed goal, not an online planner.
No integration, new action, controller restart or altered target/permission.
"""
import json,sys,hashlib
from pathlib import Path
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation
from r01_shadow import Static
root=Path(sys.argv[1]);prior=json.loads(Path(sys.argv[2]).read_bytes())
assert root.name==prior['original_run']
trace=root/'evaluation/trace.jsonl'
rows=[json.loads(x)for x in trace.read_bytes().splitlines()]
with np.load(root/'20.npz',allow_pickle=False)as z:packet=dict(z)
state=next(x['state']for x in rows if x['step']==int(packet['steps']))
s=Static(root/'actual.xml');qpos=np.array(state[1:1+s.m.nq])
assert float(packet['time'])==state[0]
np.testing.assert_array_equal(qpos[:7],packet['arm_q'])
s.reset(qpos)
path=np.array(prior['hypothetical_preview']['joints']);cmd=prior['original_command']
reports=[]
for label,q in [('recorded_before',packet['arm_q']),('predicted_last_same_target',path[-1])]:
 s.d.qpos[:]=qpos;s.d.qpos[:7]=q;mj.mj_fwdPosition(s.m,s.d)
 x,rot=s.fk(q)
 # fk updates kinematics but preserves same joints and world geometry.
 mj.mj_fwdPosition(s.m,s.d)
 contacts=[]
 for c in s.d.contact:
  g=list(map(int,c.geom));b=[int(s.m.geom_bodyid[a])for a in g]
  if not any(k in s.robot for k in b):continue
  contacts.append(dict(geom_ids=g,body_ids=b,distance_m=float(c.dist),
      geoms=[s.m.geom(a).name for a in g],bodies=[s.m.body(a).name for a in b]))
 closest=np.zeros(6)
 distance=mj.mj_geomDistance(s.m,s.d,66,119,.2,closest)
 reports.append(dict(label=label,tcp_world_m=x.tolist(),
   goal_position_error_m=float(np.linalg.norm(x-cmd['xyz'])),
   goal_rotation_error_rad=float((rot*Rotation.from_quat(cmd['quat']).inv()).magnitude()),
   contacts=contacts,palm_background_geom119_distance_m=float(distance),
   closest_points_world_m=closest.reshape(2,3).tolist()))
assert reports[0]['palm_background_geom119_distance_m']>0
assert reports[1]['goal_position_error_m']<.001
assert any(set(c['body_ids'])=={12,23}for c in reports[1]['contacts'])
print(json.dumps(dict(run=root.name,contributor='Scientist',executor='Scientist',independent_review=None,
 original_goal=cmd,source_control_step=int(packet['steps']),source_sim_s=float(packet['time']),
 reports=reports,input_sha256={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()for p in(root/'actual.xml',root/'20.npz',trace)},
 model_calls=0,physics_integrations=0,
 scope='Offline privileged world geometry at the actual pre-contact state, same original commanded pose. One existing IK endpoint, not exhaustive IK reachability or physical trial. Rigid final hand pose intersects archived background even with small kinematic endpoint error. No conclusion about alternate pose, path, contact safety, physical materials or Agent ability to foresee this from original images. Oracle result never sent online.'),indent=2))
