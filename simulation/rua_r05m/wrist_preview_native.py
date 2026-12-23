"""Actual native optional preview through preserved ViewBody, no action dispatch."""
import json,os
from pathlib import Path
import numpy as np
from rua_r05m.simple_framework import SimpleFramework
from rua_r04b.visibility import ViewBody

def main():
 policy=SimpleFramework(semantic_port=19150);cfg,tools,task,budget=policy.setup();sim=policy.sim_class(cfg);policy.started(sim);out=Path(os.environ['R04_OUTPUT'])
 try:
  sim.get_robot_snapshot()
  # inspect_scene returns matches to a previously focused target, not the
  # candidate lists. No focus before selection correctly yields None.
  sim.inspect_scene()
  candidates={camera:len(rows) for camera,rows in sim.views.items()}
  if not sim.views.get('d415'):
   (out/'audit.json').write_text(json.dumps(dict(candidate_counts=candidates,
    status='missing_candidate',language_requests=0,task_actions=0,
    scope='No candidate in original observation. Preview untested; no replacement scene or fabricated target.'),indent=2))
   raise ValueError('no_current_d415_candidate')
  before=dict(t=float(sim.d.time),q=sim.d.qpos.copy(),v=sim.d.qvel.copy(),u=sim.d.ctrl.copy(),ops=len(sim.ops),locked=sim.locked,snap=sim.snap,cfg=sim.cfg)
  results=[]
  assert sim.__class__.preview is ViewBody.preview
  for fit in (False,True):
   try:r=sim.preview(sim.snap,'d415',0,fit_wrist=fit);row=dict(fit_wrist=fit,status='returned',result=r)
   except ValueError as e:row=dict(fit_wrist=fit,status='native_refusal',reason=str(e))
   results.append(row)
   assert sim.cfg is before['cfg'] and float(sim.d.time)==before['t'] and len(sim.ops)==before['ops'] and sim.snap==before['snap'] and sim.locked==before['locked']
   for name,key in (('qpos','q'),('qvel','v'),('ctrl','u')):assert np.array_equal(getattr(sim.d,name),before[key])
  data=dict(contributor='Monitor',run=sim.run.name,actual_native_preview_results=results,original_ViewBody_preview_preserved=True,native_state_unchanged=True,language_requests=0,task_actions=0,scope='Original current snapshot two optional fit_wrist settings traverse real preserved preview. Native initialization only, no task motion. Candidate generation/IK time and possible future controller behavior are not actual execution or improved visibility; results do not prove grasp/carry/placement or shared adoption. Separate candidate, original A16 untouched.')
  data['candidate_counts']=candidates
  (out/'audit.json').write_text(json.dumps(data,indent=2));print('preview outcomes recorded; original dynamic state/cfg preserved')
  assert all(row['status']=='returned' for row in results), 'native_preview_refusal_preserved_in_audit'
 finally:sim.close()
if __name__=='__main__':main()
