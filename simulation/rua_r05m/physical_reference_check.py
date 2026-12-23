"""Native two-pose readonly Self/physical-reference validation, no task movements."""
import json,os
from pathlib import Path
import numpy as np
from rua_r05m.views_trial import ResearchViews
from plan import fk

def main():
 out=Path(os.environ['R04_OUTPUT']);rows=[]
 for key in ('R05N01','R05N02'):
  task=ResearchViews(key,semantic_port=19146);cfg,tools,prompt,budget=task.setup();sim=task.sim_class(cfg);task.started(sim)
  try:
   before=dict(t=float(sim.d.time),qpos=sim.d.qpos.copy(),qvel=sim.d.qvel.copy(),ctrl=sim.d.ctrl.copy(),ops=len(sim.ops),snap=sim.snap,locked=sim.locked,allowed=sim.planner.allowed,payload=sim.planner.payload)
   r=task.call(sim,'body_geometry',{},None);g=np.asarray(r['physical_reference']['gravity_base_m_s2']);up=np.asarray(r['physical_reference']['up_from_gravity_base']);assert np.array_equal(g,sim.m.opt.gravity) and np.allclose(up,-g/np.linalg.norm(g),rtol=0,atol=0)
   assert r['frame']=='base' and r['run_id']==sim.run.name and r['operation_number']==0 and r['sim_s']==before['t']
   assert np.array_equal(np.asarray(r['TCP']['T_base_tcp']),fk(sim.d))
   assert abs(float(np.dot(up,np.asarray(r['TCP']['axes_in_base']['y']))))<.01
   assert (before['t'],before['ops'],before['snap'],before['locked'],before['allowed'],before['payload'])==(sim.d.time,len(sim.ops),sim.snap,sim.locked,sim.planner.allowed,sim.planner.payload)
   for name in ('qpos','qvel','ctrl'):assert np.array_equal(before[name],getattr(sim.d,name))
   try:task.call(sim,'body_geometry',{'gravity_base_m_s2':[0,0,0]},None)
   except ValueError:pass
   else:raise AssertionError('readonly query accepted state mutation')
   rows.append(dict(fixture=key,run=sim.run.name,initialization_sim_s=before['t'],physical_reference=r['physical_reference'],tcp_axes=r['TCP']['axes_in_base'],state_unchanged=True,task_actions=0,vlm_calls=0,sam_calls=0))
  finally:sim.close()
 # Zero-field semantics are directly represented; no body-control or gravity configuration is modified in these native runs.
 assert rows[0]['tcp_axes']!=rows[1]['tcp_axes'] and rows[0]['physical_reference']==rows[1]['physical_reference']
 (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',native_results=rows,model_calls=0,task_actions=0,scope='Two original fixture initializations only, no task motion/closure/load changes. Exact current model gravity and encoder-FK axes plus readonly argument refusal; not real hardware gravity calibration, support plane, model understanding, improved autonomous judgement, grasp or common-branch adoption.'),indent=2));print('two original initial poses: gravity/Self exact and query leaves physical state unchanged')
if __name__=='__main__':main()
