#!/usr/bin/env python3
"""Offline analysis of the single approved uniform-limiter hardware trial."""
import csv,json,sys,hashlib,argparse
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from src.controllers.serial_chain_kinematics import SerialChainKinematics
from analyze_cartesian_outer_coupling import shapley_translation
from position_code_math import intended_position_code
ap=argparse.ArgumentParser();ap.add_argument('--log',default='logs/uniform_X_closed_20261113_01.csv');ap.add_argument('--guard',default='logs/uniform_X_guard_20261113_01');ap.add_argument('--hold',default='logs/uniform_X_final_hold_20261113_01');ap.add_argument('--output',default='results/cartesian_outer_loop/uniform_limiter_20261113');ap.add_argument('--motion-seconds',type=float,default=8.);args=ap.parse_args()
out=ROOT/args.output;out.mkdir(parents=True,exist_ok=True);src=ROOT/args.log;raw=ROOT/args.guard/'receiver/raw_can.jsonl';return_start=24+args.motion_seconds;return_end=24+2*args.motion_seconds
r=list(csv.DictReader(src.open()));t=np.array([float(x['elapsed_s']) for x in r]);wall=np.array([int(x['wall_ns']) for x in r],dtype=np.int64)
def g(s):return np.array([[float(x[f'{s}{j}']) for j in range(1,8)] for x in r])
a=g('q_actual');n=g('q_ref');c=g('correction');pub=g('q_published');p=np.array([[float(x[f'p{k}_actual']) for k in 'xyz'] for x in r]);base=(t>=10)&(t<12);p0=p[base].mean(0);move=t>=12;window=(t>=return_start-2)&(t<=return_end)
commands={j:[] for j in range(7)};gains_ok=True;kp=[540,540,495,475,108,163,108];kd=[2293,2129,1638,1474,655,573,491]
for line in raw.open():
 x=json.loads(line)
 if x.get('kind')=='command' and 1<=x.get('joint',0)<=7:
  j=x['joint']-1;d=x['decoded'];commands[j].append((x['kernel_realtime_ns'],d['q']));gains_ok &= d['kp_code']==kp[j] and d['kd_code']==kd[j] and d['v_code']==2047
wire=np.empty_like(a)
for j in range(7):
 s=np.array(sorted(commands[j]));idx=np.maximum(0,np.searchsorted(s[:,0],wall,side='right')-1);wire[:,j]=s[idx,1]
kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');rot0=kin.forward(a[np.flatnonzero(base)[0]])[:3,:3];angles=np.array([Rotation.from_matrix(kin.forward(q)[:3,:3]@rot0.T).magnitude() for q in a]);peak=int(np.argmin(np.where(move,p[:,2]-p0[2],np.inf)))
modelbase=n[base].mean(0);wirebase=wire[base].mean(0);actbase=a[base].mean(0)
shape=shapley_translation(kin,n[peak],wire[peak])-shapley_translation(kin,modelbase,wirebase);follow=shapley_translation(kin,wire[peak],a[peak])-shapley_translation(kin,wirebase,actbase)
extra={'wire_definition':'latest kernel-TX at or before CSV wall, individual joint timing','wire_gains_and_zero_vref_all_match':bool(gains_ok),'Z_min_mm':float(np.min((p[move,2]-p0[2])*1000)),'Z_max_mm':float(np.max((p[move,2]-p0[2])*1000)),'peak_time_s':float(t[peak]),'J4_at_Z_peak_deg':{'actual_minus_nominal':float(np.degrees(a[peak,3]-n[peak,3])),'wire_minus_nominal':float(np.degrees(wire[peak,3]-n[peak,3])),'wire_minus_actual':float(np.degrees(wire[peak,3]-a[peak,3]))},'J4_max_abs_wire_actual_30_40_deg':float(np.degrees(abs(wire[window,3]-a[window,3])).max()),'J4_wire_actual_abs_integral_30_40_rad_s':float(np.trapezoid(abs(wire[window,3]-a[window,3]),t[window])),'max_orientation_change_from_10s_pose_after12_deg':float(np.degrees(angles[move]).max()),'joint_peak_shape_Z_mm':shape[:,2].tolist(),'joint_peak_following_Z_mm':follow[:,2].tolist(),'strict_initial_comparability':False,'no_further_trial':True}
# Descriptive response thresholds relative to 32s; not pure-delay identification.
i0=int(np.argmin(abs(t-return_start)));response={}
for j in range(7):
 response[f'J{j+1}']={}
 for vals,label in [(wire,'wire'),(a,'actual')]:
  ids=np.flatnonzero(window&(t>=return_start)&(abs(vals[:,j]-vals[i0,j])>np.radians(.1)));response[f'J{j+1}'][label+'_first_0p1deg_s']=float(t[ids[0]]) if len(ids) else None
extra['return_response_thresholds']=response
extra['motion_leg_seconds']=args.motion_seconds;extra['return_window_s']=[return_start,return_end]
extra['J4_max_abs_wire_actual_return_deg']=float(np.degrees(abs(wire[(t>=return_start)&(t<=return_end),3]-a[(t>=return_start)&(t<=return_end),3])).max())
extra['J4_wire_actual_abs_integral_return_rad_s']=float(np.trapezoid(abs(wire[(t>=return_start)&(t<=return_end),3]-a[(t>=return_start)&(t<=return_end),3]),t[(t>=return_start)&(t<=return_end)]))
(out/'X_trial_detailed.json').write_text(json.dumps(extra,indent=2)+'\n')
hold=json.load(open(ROOT/args.hold/'outcome.json'));assert hold['static_watch_passed'];guard=json.load(open(ROOT/args.guard/'outcome.json'));assert guard['fault'] is None
latest=guard['final_snapshot']['latest'];state={'nominal_q_reference':n[-1].tolist(),'initial_correction_rad':c[-1].tolist(),'initial_filtered_velocity_rad_s':g('dq_filtered')[-1].tolist(),'retained_wire_reference':[latest[f'command_{j}'][1]['q'] for j in range(1,8)],'latest_actual_q':[latest[f'actual_{j}'][1]['q'] for j in range(1,8)],'outer_loop_running':False,'driver_pid':7746,'limiter':'uniform_headroom','requires_fresh_check_before_next_motion':True}
state['seed_reconstructs_exact_wire_codes']=[intended_position_code(x) for x in n[-1]+c[-1]-.06*g('dq_filtered')[-1]]==[intended_position_code(x) for x in state['retained_wire_reference']];assert state['seed_reconstructs_exact_wire_codes'];(out/'current_after_X.json').write_text(json.dumps(state,indent=2)+'\n')
fig,axs=plt.subplots(4,1,figsize=(12,11),sharex=True)
for j,k in enumerate('XYZ'):axs[j].plot(t,(p[:,j]-p0[j])*1000,label='actual FK');axs[j].plot(t,(np.array([float(x[f'p{k.lower()}_ref']) for x in r])-float(r[0][f'p{k.lower()}_ref']))*1000,'--',label='nominal');axs[j].set_ylabel(k+' mm');axs[j].legend()
for vals,label in [(n,'nominal'),(wire,'CAN wire'),(a,'actual')]:axs[3].plot(t,np.degrees(vals[:,3]),label=label)
axs[3].set_ylabel('J4 deg');axs[3].legend()
for ax in axs:ax.grid(alpha=.25);ax.axvline(return_start,color='.5',ls='--');ax.axvline(t[peak],color='r',ls=':')
fig.tight_layout();fig.savefig(out/'X_actual_XYZ_J4.png',dpi=160);plt.close(fig)
(out/'hardware_log_hashes.json').write_text(json.dumps({str(x.relative_to(ROOT)):hashlib.sha256(x.read_bytes()).hexdigest() for x in [src,raw]},indent=2)+'\n')
print(json.dumps(extra,indent=2))
