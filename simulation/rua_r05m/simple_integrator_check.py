"""Native hold across legacy event boundary; no model or task command."""
import json,os
from pathlib import Path
import numpy as np
from rua_r04.live import Live
from rua_r04b.visibility import ViewBody
from rua_r05m.simple_framework import SimpleFramework

def main(end_s=1.55):
 end_s=float(end_s)
 if end_s not in (1.55,4.05):raise ValueError('registered boundary diagnostic only')
 policy=SimpleFramework(semantic_port=19148);cfg,tools,prompt,budget=policy.setup()
 assert issubclass(policy.sim_class,ViewBody) and policy.sim_class.preview is ViewBody.preview
 sim=policy.sim_class(cfg);policy.started(sim)
 try:
  start=float(sim.d.time);ctrl=sim.d.ctrl.copy();first=sim.d.qpos.copy();steps=0
  # Explicit developer hold diagnostic, not an Agent action or grasp result.
  while sim.d.time<end_s:
   sim._integrate();steps+=1
  assert np.array_equal(ctrl,sim.d.ctrl) and not sim.ops and not sim.locked
  assert len(sim.cfg['objects'])==1
  assert not (sim.run/'fixture.jsonl').exists()
  assert sim.d.time>=end_s
  cfg_before=sim.cfg
  for fit in (False,True):
   try:sim.preview(snapshot_id='independent-stale-reference',view='d415',index=0,fit_wrist=fit)
   except ValueError as exc:assert 'stale' in str(exc)
   else:raise AssertionError('original stale-reference gate lost')
   assert sim.cfg is cfg_before
  result=dict(contributor='Monitor',run=sim.run.name,initial_time=start,final_time=float(sim.d.time),developer_hold_integrations=steps,initial_qpos=first.tolist(),final_qpos=sim.d.qpos.tolist(),control_reference_unchanged=True,agent_actions=0,model_requests=0,removed_callback='Event color-only callback bypassed via Live integrator; full ViewBody preview retained',preview_fit_wrist_false_and_true_reach_original_stale_gate=True,preview_cfg_restored=True,scope='New native developer hold through registered end boundary. Not grasp motion, valid-view preview benefit, autonomous success, safe contact or repair of frozen A15/A16; original outcomes unchanged.')
  Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(result,indent=2));print('both optical boundaries bypassed while original wrist-preview method and argument validation remain')
 finally:sim.close()
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
