"""Isolated deterministic 3302 replay. No policy or production controller changes."""
import numpy as np,json,sys
from pathlib import Path
from libero.libero.envs import OffScreenRenderEnv
from servo13 import Servo
from scipy.spatial.transform import Rotation
trace=list(map(json.loads,(Path(sys.argv[1])/'evaluation/trace.jsonl').read_text().splitlines()))
p=Path('runs/cross14/3302')
for start in [30,10]:
 for grip in [1,-1]:
  for hold in (["xyz","rotation"] if len(sys.argv)>2 else [False,True]):
   env=OffScreenRenderEnv(bddl_file_name=str(p/'task.bddl'),camera_heights=384,camera_widths=384,camera_depths=True)
   try:
    env.seed(101);env.reset();env.set_init_state(np.load(p/'states.npy')[0])
    cam=json.loads((p/"cameras.json").read_text())["far"];m=env.sim.model;k=m.camera_name2id("agentview")
    m.cam_pos[k]=cam["pos"];m.cam_quat[k]=cam["quat"];m.cam_fovy[k]=cam["fovy"];env.sim.forward()
    for t in trace[:start]:
     obs=env.step(np.array(t['u']))[0]
     np.testing.assert_array_equal(env.get_sim_state(),t['state'])
    def pose():
     return obs['robot0_eef_pos'].copy(),Rotation.from_quat(obs['robot0_eef_quat'])
    x,r=pose();s=Servo({});rows=[]
    for i in range(12):
     y,q=pose()
     a=np.r_[s.propose(x-y)[1],np.clip((r*q.inv()).as_rotvec()*3.5,-.35,.35),grip]
     if hold=="xyz":a[3:6]=0
     if hold=="rotation":a[:3]=0
     if not hold:a[:6]=0
     obs=env.step(a)[0]
     if start==30 and grip==1 and not hold:np.testing.assert_array_equal(env.get_sim_state(),trace[30+i]['state'])
     z,v=pose()
     rows.append(dict(u=a.tolist(),xyz_mm=((z-x)*1000).tolist(),goal_mm=((env.robots[0].controller.goal_pos-x)*1000).tolist(),angle=(v*r.inv()).magnitude(),state=env.get_sim_state().tolist()))
    print(json.dumps(dict(start=start,grip=grip,hold=hold,rows=rows)),flush=True)
   finally:env.close()
