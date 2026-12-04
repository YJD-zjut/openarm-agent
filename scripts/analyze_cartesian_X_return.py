#!/usr/bin/env python3
"""Offline only: raw CSV/CAN alignment and command/plant error separation."""
import csv,json,sys,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from analyze_cartesian_outer_coupling import shapley_translation
from src.controllers.serial_chain_kinematics import SerialChainKinematics
out=ROOT/'results/cartesian_outer_loop/X_return_diagnosis_20261113';out.mkdir(exist_ok=True)
source=ROOT/'logs/cartesian_X_closed_20261112_01.csv';raw=ROOT/'logs/cartesian_X_closed_guard_20261112_01/receiver/raw_can.jsonl'
rows=list(csv.DictReader(source.open()));t=np.array([float(r['elapsed_s']) for r in rows]);wall=np.array([int(r['wall_ns']) for r in rows],dtype=np.int64)
def col(p):return np.array([[float(r[f'{p}{j}']) for j in range(1,8)] for r in rows])
n=col('q_ref');a=col('q_actual');pub=col('q_published');cmd=col('q_cmd');corr=col('correction');damp=col('damping');vel=col('dq_actual')
# Decode raw CAN is already retained in every original record. No new bus access.
streams={(k,j):[] for k in ['command','actual'] for j in range(7)}
for line in raw.open():
 r=json.loads(line);k=r.get('kind');j=r.get('joint',0)-1
 if (k,j) in streams:streams[k,j].append((r['kernel_realtime_ns'],r['decoded']['q'],r['decoded'].get('v',0),r['host_wall_ns']))
for k in streams:streams[k]=np.array(sorted(streams[k]),dtype=np.float64)
wire=np.zeros_like(a);wire_stamp=np.zeros_like(a);next_latency=np.zeros_like(a);match=np.zeros_like(a,dtype=bool)
for j in range(7):
 s=streams['command',j];ix=np.clip(np.searchsorted(s[:,0],wall,side='right')-1,0,len(s)-1);wire[:,j]=s[ix,1];wire_stamp[:,j]=s[ix,0]
 for i,w in enumerate(wall):
  k=np.searchsorted(s[:,0],w);z=s[k:k+15];hit=np.flatnonzero(np.abs(z[:,1]-pub[i,j])<.000191)
  if len(hit):match[i,j]=True;next_latency[i,j]=(z[hit[0],0]-w)/1e6
  else:next_latency[i,j]=np.nan
m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
p=np.array([m.forward(q)[:3,3] for q in a]);pn=np.array([m.forward(q)[:3,3] for q in n]);pw=np.array([m.forward(q)[:3,3] for q in wire]);base=(t>=10)&(t<12);p0=p[base].mean(0)
sel=np.flatnonzero((t>=30)&(t<=40));dt=np.r_[.02,np.diff(t)];rate=np.vstack([np.zeros(7),np.diff(corr,axis=0)])/dt[:,None]
J=np.array([m.numerical_jacobian(a[i])[:3] for i in sel]);e=pn[sel]-p[sel];delta=np.array([j.T@np.linalg.solve(j@j.T+.02**2*np.eye(3),x) for j,x in zip(J,e)])
delta[np.linalg.norm(e,axis=1)<=.001]=0
lim=.01*dt[sel,None];clipped=np.clip(delta,-lim,lim);uniform=delta*np.minimum(1,lim/np.maximum(np.max(abs(delta),axis=1,keepdims=True),1e-30))
vc=np.einsum('nij,nj->ni',J,clipped)/dt[sel,None];vu=np.einsum('nij,nj->ni',J,uniform)/dt[sel,None];vr=np.einsum('nij,nj->ni',J,delta)/dt[sel,None]
# Changes of command-shaping and motor-following terms sum exactly to actual FK change.
shape=pw-pn;follow=p-pw;shape0=shape[base].mean(0);follow0=follow[base].mean(0)
peak=int(np.argmin(p[:,2]-p0[2]));snap=[]
for time in [30,32,33,34,34.840285,36,38,40]:
 i=int(np.argmin(abs(t-time)));snap.append(dict(t=float(t[i]),actual_delta_xyz_mm=(p[i]-p0)*1000,actual_minus_nominal_deg=np.degrees(a[i]-n[i]),wire_minus_nominal_deg=np.degrees(wire[i]-n[i]),wire_minus_actual_deg=np.degrees(wire[i]-a[i]),corr_deg=np.degrees(corr[i]),damping_deg=np.degrees(damp[i]),shape_delta_xyz_mm=(shape[i]-shape0)*1000,following_delta_xyz_mm=(follow[i]-follow0)*1000,shape_joint_z_mm=(shapley_translation(m,n[i],wire[i])-shapley_translation(m,n[base].mean(0),wire[base].mean(0)))[:,2],following_joint_z_mm=(shapley_translation(m,wire[i],a[i])-shapley_translation(m,wire[base].mean(0),a[base].mean(0)))[:,2]))
active=np.linalg.norm(e,axis=1)>.001
observed=np.vstack([np.zeros(7),np.diff(corr,axis=0)])[sel]
common=np.zeros_like(a);feedback_ages=[]
for j in range(7):
 s=streams['actual',j];ix=np.clip(np.searchsorted(s[:,0],wall,side='right')-1,0,len(s)-1);common[:,j]=s[ix,1];feedback_ages.append((wall-s[ix,0])/1e6)
common_p=np.array([m.forward(q)[:3,3] for q in common[sel]])
summary=dict(active_correction_samples=int(active.sum()),component_clip_opposes_required_Z_active_fraction=float(np.mean((vc[:,2]*e[:,2]<0)[active])),offline_rate_reconstruction_max_error_rad=float(np.max(abs(observed-clipped))),common_time_CAN_vs_CSV_position_max_mm=float(np.max(np.linalg.norm(common_p-p[sel],axis=1))*1000),common_time_CAN_Z_min_from_CSV_baseline_mm=float(np.min(common_p[:,2]-p0[2])*1000),common_time_feedback_age_ms_max=np.max(np.array(feedback_ages)[:,sel],axis=1),sources={str(x.relative_to(ROOT)):hashlib.sha256(x.read_bytes()).hexdigest() for x in [source,raw,ROOT/'generated/v10_bimanual_stock_gravity.urdf',Path(__file__)]},window_s=[30,40],wire_definition='Last CAN kernel-TX timestamp <= CSV sample wall time; CSV publication occurs AFTER logging. Future match is checked separately, not substituted as simultaneous command.',future_command_match_fraction=match[sel].mean(0),future_command_latency_ms_p50=np.nanmedian(next_latency[sel],axis=0),future_command_latency_ms_max=np.nanmax(next_latency[sel],axis=0),wire_vs_csv_published_max_rad=np.max(abs(wire[sel]-pub[sel]),axis=0),cycle_ms_range=[dt[sel].min()*1000,dt[sel].max()*1000],state_age_ms_range=[min((wall[i]-int(rows[i]['state_stamp_ns']))/1e6 for i in sel),max((wall[i]-int(rows[i]['state_stamp_ns']))/1e6 for i in sel)],correction_rate_max_rad_s=np.max(abs(rate[sel]),axis=0),rate_clipped_fraction_per_joint=np.mean(abs(delta)>lim+1e-12,axis=0),component_clip_opposes_required_Z_fraction=float(np.mean(vc[:,2]*e[:,2]<0)),uniform_clip_opposes_required_Z_fraction=float(np.mean(vu[:,2]*e[:,2]<0)),component_clip_Z_velocity_mm_s_range=[vc[:,2].min()*1000,vc[:,2].max()*1000],uniform_clip_Z_velocity_mm_s_range=[vu[:,2].min()*1000,vu[:,2].max()*1000],snapshots=snap)
def serial(x):return x.tolist() if isinstance(x,np.ndarray) else float(x)
(out/'analysis.json').write_text(json.dumps(summary,indent=2,default=serial)+'\n')
with (out/'synchronized_30_40.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['t_s']+[f'{g}{j}' for g in ['nominal','wire','actual','wire_minus_nominal','wire_minus_actual','correction','correction_rate','feedback_velocity'] for j in range(1,8)]+['shape_Z_delta_mm','following_Z_delta_mm','actual_Z_delta_mm','component_clip_Z_mm_s','uniform_clip_Z_mm_s','cycle_ms'])
 for k,i in enumerate(sel):w.writerow([t[i]]+np.concatenate([n[i],wire[i],a[i],wire[i]-n[i],wire[i]-a[i],corr[i],rate[i],vel[i]]).tolist()+[(shape[i,2]-shape0[2])*1000,(follow[i,2]-follow0[2])*1000,(p[i,2]-p0[2])*1000,vc[k,2]*1000,vu[k,2]*1000,dt[i]*1000])
with PdfPages(out/'X_return_figures.pdf') as pdf:
 def save(fig,name):
  for ax in fig.axes:ax.grid(alpha=.25);ax.axvline(32,color='.6',ls='--');ax.axvline(t[peak],color='red',ls=':');ax.set_xlim(30,40)
  fig.tight_layout();fig.savefig(out/f'{name}.png',dpi=150);pdf.savefig(fig);plt.close(fig)
 fig,axs=plt.subplots(7,1,figsize=(12,14),sharex=True)
 for j,ax in enumerate(axs):
  for v,label in [(n,'nominal'),(wire,'CAN wire, last sent'),(a,'actual')]:ax.plot(t,np.degrees(v[:,j]),label=label,lw=1)
  ax.set_ylabel(f'J{j+1} deg');ax.legend(ncol=3,fontsize=7)
 save(fig,'seven_joint_references')
 fig,axs=plt.subplots(7,1,figsize=(12,14),sharex=True)
 for j,ax in enumerate(axs):
  ax.plot(t,np.degrees(wire[:,j]-n[:,j]),label='wire - nominal');ax.plot(t,np.degrees(wire[:,j]-a[:,j]),label='wire - actual');ax.set_ylabel(f'J{j+1} deg');ax.legend(fontsize=7)
 save(fig,'seven_joint_error_split')
 fig,axs=plt.subplots(4,1,figsize=(12,11),sharex=True)
 for j,k in enumerate('XYZ'):axs[j].plot(t,(p[:,j]-p0[j])*1000,label='actual FK');axs[j].plot(t,(pn[:,j]-pn[base,j].mean())*1000,'--',label='nominal FK');axs[j].set_ylabel(k+' mm');axs[j].legend()
 axs[3].plot(t,(shape[:,2]-shape0[2])*1000,label='command shape contribution');axs[3].plot(t,(follow[:,2]-follow0[2])*1000,label='following contribution');axs[3].plot(t,(p[:,2]-p0[2])*1000,'k',label='actual Z');axs[3].legend(fontsize=8);save(fig,'XYZ_and_exact_Z_split')
 fig,axs=plt.subplots(4,1,figsize=(12,11),sharex=True)
 for j in range(7):
  axs[0].plot(t,corr[:,j],label=f'J{j+1}');axs[1].plot(t,rate[:,j]);axs[2].plot(t,vel[:,j])
 axs[0].legend(ncol=7,fontsize=7);axs[0].set_ylabel('Correction rad');axs[1].set_ylabel('Correction rad/s');axs[2].set_ylabel('Feedback rad/s');axs[3].plot(t,dt*1000,label='cycle ms');axs[3].plot(t,[(w-int(r['state_stamp_ns']))/1e6 for w,r in zip(wall,rows)],label='state age ms');axs[3].legend();save(fig,'correction_velocity_timing')
 fig,axs=plt.subplots(2,1,figsize=(12,7),sharex=True)
 axs[0].plot(t[sel],e[:,2]*1000,label='required Z error');axs[0].legend();axs[0].set_ylabel('mm')
 for v,label in [(vc,'component clipping (current)'),(vu,'uniform scaling (offline alternative)')]:axs[1].plot(t[sel],v[:,2]*1000,label=label)
 axs[1].set_ylabel('J * correction-rate: Z mm/s');axs[1].legend();save(fig,'rate_limiter_direction')
# Sparse exact geometric allocations at every 5th sample; no smoothing of originals.
ids=sel[::5];nom0=n[base].mean(0);wire0=wire[base].mean(0);act0=a[base].mean(0)
bs=shapley_translation(m,nom0,wire0);bf=shapley_translation(m,wire0,act0)
geo_s=np.array([shapley_translation(m,n[i],wire[i])-bs for i in ids]);geo_f=np.array([shapley_translation(m,wire[i],a[i])-bf for i in ids])
with (out/'geometric_Z_split_100ms.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['t_s']+[f'{g}_J{j}_mm' for g in ['command_shape','motor_following'] for j in range(1,8)])
 for k,i in enumerate(ids):w.writerow([t[i]]+geo_s[k,:,2].tolist()+geo_f[k,:,2].tolist())
fig,axs=plt.subplots(2,1,figsize=(12,8),sharex=True)
for j in [0,3,6]:
 axs[0].plot(t[ids],geo_s[:,j,2],label=f'J{j+1}');axs[1].plot(t[ids],geo_f[:,j,2],label=f'J{j+1}')
for ax,title in zip(axs,['Command-shaping Z allocation, change vs initial hold','Motor-following Z allocation, change vs initial hold']):ax.set_title(title);ax.set_ylabel('mm');ax.legend();ax.grid(alpha=.25);ax.axvline(32,color='.6',ls='--');ax.axvline(t[peak],color='red',ls=':')
fig.tight_layout();fig.savefig(out/'J1_J4_J7_geometric_Z.png',dpi=150);plt.close(fig)
print(json.dumps(summary,default=serial))
