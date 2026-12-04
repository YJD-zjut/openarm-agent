#!/usr/bin/env python3
"""Offline planner and metric checks only; synthetic feedback is not motor evidence."""
import json,sys
from pathlib import Path
import numpy as np
from local_x5_reference import design,metrics,SerialChainKinematics,ROOT
from position_code_math import intended_position_code
from j4_terminal_test import validate
state=json.loads((ROOT/'generated/j4_terminal_test/last_j4_hold_state.json').read_text());low=np.array(state['nominal_q']);t,q=design(low);review=validate(t,q);assert np.array_equal(q[0],q[-1]);assert np.array_equal(q[0],low);raised=q[np.argmin(abs(t-20))];goal=q[np.argmin(abs(t-30))];assert np.array_equal(q[np.argmin(abs(t-40))],raised)
first=q[0].copy();first[3]+=state['correction_rad'];assert [intended_position_code(x) for x in first]==[intended_position_code(x) for x in state['wire_q']]
m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');assert np.linalg.norm((m.forward(goal)[:3,3]-m.forward(raised)[:3,3])-[.005,0,0])<1e-5
rows=[]
for tt,qq in zip(t,q):
 p=m.forward(qq)[:3,3];r={'elapsed_s':str(tt),**{f'q_actual{j+1}':str(x) for j,x in enumerate(qq)},**{f'p{k}_actual':str(x) for k,x in zip('xyz',p)}};rows.append(r)
result=metrics(rows);assert result['completed'];assert result['legs']['X_out']['relative_goal_error_norm_mm']<.01;assert result['legs']['X_back']['relative_goal_error_norm_mm']<1e-9;assert result['actual_orientation_excursion_max_deg']<1
assert not metrics(rows[:100])['completed']
# Ensure dynamic Z is evaluated ONLY within local X, separately from intentional raising.
modified=[dict(r) for r in rows]
for r in modified:
 if 22<float(r['elapsed_s'])<23:r['pz_actual']=str(float(r['pz_actual'])-.003)
bad=metrics(modified);assert bad['Z_excursion_mm_min_max'][0]<-2.9
report={'offline_passed':True,'hardware_tested':False,'reference':review,'warm_wire_codes_match':True,'ideal_synthetic_metrics':result,'injected_dynamic_Z_detected':True};(ROOT/'results/local_XY_next_review_20261113/program_checks.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS offline: continuous raise/X5/back/park, joint limits/dynamics, current correction warm binding, synthetic task metrics, partial-trial rejection, dynamic Z detection; no hardware I/O')
