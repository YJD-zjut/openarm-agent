#!/usr/bin/env python3
"""Offline tests only. No ROS/CAN, live state writes, or new analysis documents."""
import csv,json,tempfile
from pathlib import Path
import numpy as np
import test_cartesian_X5_shared_state as runner
from local_x5_reference import anchored_design,metrics,SerialChainKinematics,ROOT
src=ROOT/'logs/cartesian_X5_shared_20261113_172147';old=list(csv.DictReader((src/'motion.csv').open()));told=np.array([float(r['elapsed_s']) for r in old]);base=(told>=19)&(told<20);nominal=np.array([[float(r[f'q_ref{j}']) for j in range(1,8)] for r in old])[base].mean(0);anchor=np.array(json.load(open(src/'summary.json'))['local_X5_task']['actual_anchor_XYZ_m']);low=np.array(json.load(open(src/'current_state.json'))['nominal_q']);t,q=anchored_design(nominal,anchor,low);runner.validate(t,q);assert np.array_equal(q[0],nominal) and np.array_equal(q[-1],low)
m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');out=q[np.argmin(abs(t-12))];back=q[np.argmin(abs(t-22))];assert np.linalg.norm(m.forward(out)[:3,3]-anchor-[.005,0,0])<1e-5;assert np.linalg.norm(m.forward(back)[:3,3]-anchor)<1e-5
# The old nominal start differs from the measured anchor; ensure evaluator uses
# the SAME explicit measured anchor as planner rather than the nominal start.
assert np.linalg.norm(m.forward(nominal)[:3,3]-anchor)>.001
rows=[]
for tt,qq in zip(t,q):
 p=m.forward(qq)[:3,3];r={'elapsed_s':str(tt),**{f'q_actual{j+1}':str(x) for j,x in enumerate(qq)}}
 for k,x in zip('xyz',p):r[f'p{k}_actual']=r[f'p{k}_ref']=str(x)
 rows.append(r)
result=metrics(rows,actual_anchor=anchor,anchor_q=nominal,base_window=(1,2),task_window=(2,22),legs=[('X_out',2,12,np.array([.005,0,0])),('X_back',12,22,np.zeros(3))]);assert result['completed'];assert result['legs']['X_out']['relative_goal_error_norm_mm']<.01 and result['legs']['X_back']['relative_goal_error_norm_mm']<.01;assert max(abs(np.array(result['start_drift_from_planning_anchor_mm'])))>1
assert not metrics(rows[:50],actual_anchor=anchor,base_window=(1,2),task_window=(2,22))['completed']
a=runner.capture_anchor(src/'final_hold/raw_can.jsonl');assert a['samples']>50 and np.isfinite(a['XYZ_m']).all()
original=runner.execute
try:
 with tempfile.TemporaryDirectory() as temp:
  calls=[]
  def fail_first(*args,**kwargs):calls.append(kwargs['stage']);raise RuntimeError('Simulated raised hold failure')
  runner.execute=fail_first
  try:runner.execute_actual_anchor(Path(temp),2.)
  except RuntimeError:pass
  else:raise RuntimeError('Failed first phase continued')
  assert calls==['raise']
 with tempfile.TemporaryDirectory() as temp:
  calls=[];context={'deadband_mm':2.,'continuity_token':123}
  def succeed(out,db,stage,context=None):
   calls.append(stage)
   if stage=='raise':return {'deadband_mm':2.,'continuity_token':123}
   assert context['continuity_token']==123 and db==2.;return {'completed':True}
  runner.execute=succeed;assert runner.execute_actual_anchor(Path(temp),2.)['completed'];assert calls==['raise','anchored']
finally:runner.execute=original
print('PASS offline: measured-anchor targets and metrics agree; first/park references continuous; IK/limits/dynamics; captured sample anchor; partial-trial rejection; failed raise never starts local motion. No hardware I/O.')
