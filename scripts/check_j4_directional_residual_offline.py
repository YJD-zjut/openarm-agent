#!/usr/bin/env python3
"""Phenomenological check only; no physical friction identification or control output."""
import csv,json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/drive_semantics_20261113';r=list(csv.DictReader(open(ROOT/'results/action_readiness_20261113/effort_audit/J4_aligned.csv')))
t=np.array([float(x['t']) for x in r]);q=np.array([float(x['q']) for x in r]);est=np.array([float(x['estimated']) for x in r]);ff=np.array([float(x['ff']) for x in r]);residual=est-ff/.75
negative=float(residual[(t>=20)&(t<28)].mean());positive=float(residual[(t>=34)&(t<41.3)].mean());bias=(positive+negative)/2;fc=(positive-negative)/2
cases=[('X_uniform','uniform_X_guard_20261113_01'),('X_legacy','cartesian_X_closed_guard_20261112_01'),('Y_001','cartesian_Y_rate001_guard_20261112_01'),('Y_repeat','cartesian_Y_repeat_guard_20261112_01')];validation={}
for name,folder in cases:
 raw=ROOT/'logs'/folder/'receiver/raw_can.jsonl';log='uniform_X_closed_20261113_01' if name=='X_uniform' else 'cartesian_X_closed_20261112_01' if name=='X_legacy' else 'cartesian_Y_rate001_20261112_01' if name=='Y_001' else 'cartesian_Y_repeat_20261112_01';rows=list(csv.DictReader(open(ROOT/'logs'/f'{log}.csv')));origin=int(np.median([int(x['wall_ns'])-int(float(x['elapsed_s'])*1e9) for x in rows]));cmd=[];actual=[]
 for line in raw.open():
  x=json.loads(line)
  if x.get('joint')==4 and x.get('kind') in ['command','actual']:(cmd if x['kind']=='command' else actual).append((x['kernel_realtime_ns'],x['decoded']))
 cmd.sort();actual.sort();ct=np.array([x[0] for x in cmd],dtype=np.int64);at=np.array([x[0] for x in actual],dtype=np.int64);ids=np.searchsorted(ct,at,side='right')-1;valid=ids>=0;time=(at[valid]-origin)/1e9;ids=ids[valid];ac=[x[1] for k,x in enumerate(actual) if valid[k]];cm=[cmd[k][1] for k in ids];net=np.array([c['kp']*(c['q']-a['q'])+c['kd']*(c['v']-a['v'])+c['ff']-c['ff']/.75 for c,a in zip(cm,ac)])
 phases={}
 for phase,lo,hi in [('out_hold',30,32),('final_hold',62,64)]:
  mask=(time>=lo)&(time<hi);meas=float(net[mask].mean());nearest_sign=1 if abs(meas-positive)<abs(meas-negative) else -1
  phases[phase]={'model_residual_mean_sdk':meas,'distance_to_nearest_fitted_band_sdk':min(abs(meas-positive),abs(meas-negative)),'nearest_band_sign_for_comparison_only':nearest_sign}
 validation[name]=phases
result={'physical_friction_identified':False,'hypothesis_only':True,'not_deployable_compensation':True,'assumed_gravity_reference':'sentFF/0.75, model only','fit_negative_hold_residual_sdk':negative,'fit_positive_hold_residual_sdk':positive,'fitted_bias_sdk':bias,'fitted_halfwidth_sdk':fc,'two_window_fit_is_not_validation':True,'other_run_hold_checks':validation,'validation_does_not_use_true_friction_direction_labels':True};(OUT/'directional_residual_check.json').write_text(json.dumps(result,indent=2)+'\n')
fig,axs=plt.subplots(2,1,figsize=(11,8));
for lo,hi,label,color in [(10,12,'initial hold','gray'),(12,16,'X outward','tab:blue'),(20,28,'out hold','cyan'),(28,32,'return','tab:red'),(34,41.3,'return hold','orange')]:
 m=(t>=lo)&(t<hi);axs[0].plot(np.degrees(q[m]),est[m],'.',markersize=2,label=label,color=color)
axs[0].set_xlabel('J4 feedback deg');axs[0].set_ylabel('host estimated torque, SDK units');axs[0].legend(fontsize=8)
axs[1].plot(t,residual);axs[1].axhline(positive,color='r',ls='--',label='positive hold residual');axs[1].axhline(negative,color='b',ls='--',label='negative hold residual');axs[1].axhline(bias,color='.5',ls=':',label='fit center');axs[1].set_xlim(10,42);axs[1].set_ylabel('estimate - model gravity');axs[1].set_xlabel('s');axs[1].legend(fontsize=8)
for ax in axs:ax.grid(alpha=.25)
fig.suptitle('Directional/history signature only; not calibrated friction');fig.tight_layout();fig.savefig(OUT/'J4_directional_residual.png',dpi=160);plt.close(fig);print(json.dumps(result,indent=2))
