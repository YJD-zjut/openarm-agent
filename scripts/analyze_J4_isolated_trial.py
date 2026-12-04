#!/usr/bin/env python3
"""Offline evaluation of the single approved J4 target-isolation trial."""
import csv,json,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/J4_isolated_20261113';path=ROOT/'logs/J4_isolated_20261113_01.csv';raw=ROOT/'logs/J4_isolated_guard_20261113_01/receiver/raw_can.jsonl'
r=list(csv.DictReader(path.open()));t=np.array([float(x['elapsed_s']) for x in r]);wall=np.array([int(x['wall_ns']) for x in r]);origin=int(np.median(wall-np.rint(t*1e9).astype(np.int64)))
def g(p):return np.array([[float(x[p+str(j)]) for j in range(1,8)] for x in r])
a=g('q_actual');pub=g('q_published');ref=g('q_ref');v=g('dq_actual');p=np.array([[float(x['p'+k+'_actual']) for k in 'xyz'] for x in r]);streams={j:[] for j in range(7)};fa=[];kp=[540,540,495,475,108,163,108];kd=[2293,2129,1638,1474,655,573,491];gains=True;codes={j:set() for j in range(7)}
for line in raw.open():
 x=json.loads(line)
 if x.get('kind')=='command' and 1<=x.get('joint',0)<=7:
  j=x['joint']-1;d=x['decoded'];streams[j].append((x['kernel_realtime_ns'],d));codes[j].add(int.from_bytes(bytes.fromhex(x['data'])[:2],'big'));gains &= (d['kp_code'],d['kd_code'],d['v_code'])==(kp[j],kd[j],2047)
 elif x.get('kind')=='actual' and x.get('joint')==4:fa.append((x['kernel_realtime_ns'],x['decoded']))
wire=np.zeros_like(a);eff=[];ft=[];estimate=[]
for j in range(7):
 s=sorted(streams[j]);st=np.array([x[0] for x in s],dtype=np.int64);ix=np.maximum(0,np.searchsorted(st,wall,side='right')-1);wire[:,j]=[s[k][1]['q'] for k in ix]
 if j==3:
  for stamp,d in fa:
   k=np.searchsorted(st,stamp,side='right')-1
   if k<0:continue
   c=s[k][1];ft.append((stamp-origin)/1e9);eff.append(d['effort']);estimate.append(c['kp']*(c['q']-d['q'])+c['kd']*(c['v']-d['v'])+c['ff'])
ft=np.array(ft);eff=np.array(eff);estimate=np.array(estimate);base=(t>=10)&(t<12);phases={};sequence=[('plus1',12,15,27,1),('return_from_plus',27,30,42,-1),('minus1',42,45,57,-1),('return_from_minus',57,60,72,1)]
for name,start,stop,end,direction in sequence:
 before=(t>=start-2)&(t<start);late=(t>=end-2)&(t<end);window=(t>=start)&(t<end);ix=np.flatnonzero(window);q0=a[before].mean(0);w0=wire[before].mean(0);q1=a[late].mean(0);w1=wire[late].mean(0);cross=[]
 for i in ix:
  if i+2<len(t) and np.all(direction*(a[i:i+3,3]-q0[3])>=np.radians(.1)):cross.append(i)
 em=(ft>=end-2)&(ft<end)
 phases[name]={'time_window_s':[start,stop,end],'J4_sent_increment_deg':float(np.degrees(w1[3]-w0[3])),'J4_actual_increment_deg':float(np.degrees(q1[3]-q0[3])),'J4_actual_increment_from_trial_initial_deg':float(np.degrees(q1[3]-a[base,3].mean())),'J4_final_wire_actual_mean_deg':float(np.degrees((wire-a)[late,3].mean())),'J4_actual_late_hold_span_deg':float(np.degrees(np.ptp(a[late,3]))),'J4_first_sustained_0p1deg_after_leg_start_s':float(t[cross[0]]-start) if cross else None,'effort_late_hold_mean_sdk':float(eff[em].mean()),'TCP_late_delta_from_trial_initial_mm':((p[late].mean(0)-p[base].mean(0))*1000).tolist()}
summary={'complete':bool(t[-1]>=71.9),'recorded_s':float(t[-1]),'samples':len(t),'only_J4_wire_codes_changed':all(len(codes[j])==1 for j in [0,1,2,4,5,6]),'all_original_gains_vref_match':bool(gains),'other_six_actual_max_increment_from_baseline_deg':{f'J{j+1}':float(np.degrees(abs(a[:,j]-a[base,j].mean())).max()) for j in [0,1,2,4,5,6]},'phases':phases,'final_actual_joint_residual_deg':np.degrees(a[t>=70].mean(0)-a[base].mean(0)).tolist(),'final_TCP_return_residual_mm':((p[t>=70].mean(0)-p[base].mean(0))*1000).tolist(),'all_TCP_is_encoder_FK_only':True,'friction_or_fault_not_uniquely_identified':True}
(OUT/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
guard=json.load(open(ROOT/'logs/J4_isolated_guard_20261113_01/outcome.json'));latest=guard['final_snapshot']['latest'];saved=json.load(open(OUT/'closed_state_before_isolation.json'));current=[latest[f'command_{j}'][1]['q'] for j in range(1,8)];restored=np.max(abs(np.array(current)-saved['retained_wire_reference']))<1e-12
state={'driver_pid':7746,'outer_loop_running':False,'diagnostic_open_publisher_running':False,'retained_wire_reference':current,'latest_actual_q':[latest[f'actual_{j}'][1]['q'] for j in range(1,8)],'saved_closed_state':saved,'original_wire_codes_restored':bool(restored),'no_correction_reset':True,'requires_fresh_binding_before_next_motion':True}
(OUT/'current_after_isolation.json').write_text(json.dumps(state,indent=2)+'\n')
fig,axs=plt.subplots(4,1,figsize=(12,12),sharex=True)
axs[0].plot(t,np.degrees(wire[:,3]-wire[base,3].mean()),label='J4 wire');axs[0].plot(t,np.degrees(a[:,3]-a[base,3].mean()),label='J4 actual');axs[0].set_ylabel('J4 increment deg');axs[1].plot(t,np.degrees(wire[:,3]-a[:,3]),label='wire - actual');axs[1].set_ylabel('deg');axs[2].plot(ft,eff,label='raw effort');axs[2].plot(ft,estimate,'--',lw=.7,label='MIT estimate');axs[2].set_ylabel('SDK torque units')
for j in [0,1,2,4,5,6]:axs[3].plot(t,np.degrees(a[:,j]-a[base,j].mean()),label=f'J{j+1}')
axs[3].set_ylabel('Other actual deg');axs[3].set_xlabel('s')
for ax in axs:
 ax.set_xlim(0,72);ax.grid(alpha=.25);ax.legend(fontsize=8,ncol=6)
 for x in [12,15,27,30,42,45,57,60]:ax.axvline(x,color='.7',lw=.6)
fig.tight_layout();fig.savefig(OUT/'J4_isolation.png',dpi=160);fig.savefig(OUT/'J4_isolation.pdf');plt.close(fig)
(OUT/'log_hashes.json').write_text(json.dumps({str(x.relative_to(ROOT)):hashlib.sha256(x.read_bytes()).hexdigest() for x in [path,raw]},indent=2)+'\n');print(json.dumps(summary,indent=2))
