from pathlib import Path
import os,json,numpy as np
from rua_r05m.body_geometry import BodyGeometryView
from rua_r05m.semantic_bar_trial import BarTask
class Candidate(BodyGeometryView,BarTask):pass
p=Path(os.environ['R04_OUTPUT']);old=BarTask(semantic_port=0);new=Candidate(semantic_port=0);a=old.setup();b=new.setup()
assert a[0]==b[0]and a[2:]==b[2:]and b[1][:-1]==a[1]and b[1][-1]['function']['name']=='body_geometry'
sim=new.sim_class(b[0]);new.started(sim)
try:
 sim.get_robot_snapshot()
 before=dict(time=float(sim.d.time),qpos=sim.d.qpos.copy(),qvel=sim.d.qvel.copy(),ctrl=sim.d.ctrl.copy(),op=len(sim.ops),snap=sim.snap,lock=sim.locked,allowed=sim.planner.allowed,payload=sim.planner.payload)
 r=new.call(sim,'body_geometry',{},None)
 assert r['run_id']==sim.run.name and r['sim_s']==sim.d.time and r['operation_number']==len(sim.ops)
 assert r['executed']is False and r['dispatch_authorization']is None
 for label,key in [('qpos','qpos'),('qvel','qvel'),('ctrl','ctrl')]:assert np.array_equal(before[label],getattr(sim.d,key))
 assert(before['time'],before['op'],before['snap'],before['lock'],before['allowed'],before['payload'])==(sim.d.time,len(sim.ops),sim.snap,sim.locked,sim.planner.allowed,sim.planner.payload)
 try:new.call(sim,'body_geometry',dict(slide_m=0),None)
 except ValueError:pass
 else:raise AssertionError('query allowed setting control argument')
 assert np.array_equal(before['qpos'],sim.d.qpos)and before['time']==sim.d.time
 assert r['interface_references'][0]['collision_geometry_min_distance_m']>r['interface_references'][1]['collision_geometry_min_distance_m']>0
 (p/'audit.json').write_text(json.dumps(dict(run=sim.run.name,result=r,original_cfg_tools_system_prompt_budget_preserved=True,all_observed_state_unchanged=True,control_argument_refused=True,vlm_requests=0,sam_requests=0,action_requests=0,scope='Actual native initial450 substeps then read-only query, not Agent selection/understanding or downstream benefit. Only current simulated body geometry and original tool references.'),indent=2));print('native query and negative-control arguments passed, original state and policy preserved')
finally:sim.close()
