#!/usr/bin/env python3
"""Fixed historical feedback analysis only; does not simulate a new robot response."""
import csv,json,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'results/cartesian_outer_loop/uniform_limiter_20261113'
r=list(csv.DictReader((out/'fixed_feedback_replay.csv').open()));raw=list(csv.DictReader((ROOT/'logs/cartesian_X_closed_20261112_01.csv').open()))
t=np.array([float(x['t_s']) for x in r]);assert len(r)==len(raw)
def fields(names):return np.array([[float(x[k]) for k in names] for x in r])
def group(s):return fields([f'{s}{i}' for i in range(1,8)])
active=fields(['active'])[:,0]>0;win=(t>=30)&(t<=40);e=np.array([[float(x[k]) for k in ['ex','ey','ez']] for x in raw]);data={}
rawv=fields(['raw_X','raw_Y','raw_Z']);zero=np.linalg.norm(rawv,axis=1)<1e-15
for mode in ['legacy','uniform']:
 v=fields([f'{mode}_{k}' for k in 'XYZ']);inc=group(mode+'_increment');corr=group(mode+'_correction');den=np.linalg.norm(v,axis=1)*np.linalg.norm(rawv,axis=1);angle=np.zeros(len(t));mask=den>1e-20;angle[mask]=np.degrees(np.arccos(np.clip(np.sum(v[mask]*rawv[mask],axis=1)/den[mask],-1,1)))
 data[mode]=dict(max_direction_angle_deg_30_40=float(angle[win&active].max()),Z_opposes_error_samples_30_40=int(np.sum(win&active&(v[:,2]*e[:,2]<-1e-16))),max_abs_correction_rad_30_40=np.max(abs(corr[win]),axis=0).tolist(),max_abs_correction_rad_full=np.max(abs(corr),axis=0).tolist(),final_correction_rad=corr[-1].tolist(),max_abs_rate_rad_s=float(np.max(abs(inc[1:])/np.diff(t)[:,None])))
 data[mode]['direction_angle']=angle
sc=fields(['rate_scale','headroom_scale','selected_scale']);summary=dict(samples=len(r),window_samples=int(win.sum()),active_window_samples=int(np.sum(win&active)),window_rate_limited_samples=int(np.sum(win&active&(sc[:,0]<1-1e-12))),window_headroom_limited_samples=int(np.sum(win&active&(sc[:,1]<sc[:,0]-1e-12))),full_headroom_limited_samples=int(np.sum(active&(sc[:,1]<sc[:,0]-1e-12))),zero_scale_active_samples=int(np.sum(active&(sc[:,2]==0))),limiter_formula='s=min(1, min_j(rate*dt/abs(delta_j)), min_j(directional_remaining_room_j/abs(delta_j))); increment=s*delta',fixed_feedback_only=True,hardware_tested=False)
summary['modes']={k:{a:b for a,b in v.items() if a!='direction_angle'} for k,v in data.items()}
summary['hashes']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'logs/cartesian_X_closed_20261112_01.csv',out/'fixed_feedback_replay.csv',ROOT/'ros2/cartesian_outer_loop/core.hpp',ROOT/'ros2/cartesian_outer_loop/node.cpp',ROOT/'ros2/cartesian_outer_loop/limiter_replay.cpp']}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
with PdfPages(out/'comparison.pdf') as pdf:
 def save(fig,name,window=True):
  for ax in fig.axes:
   if window:ax.set_xlim(30,40)
   ax.grid(alpha=.25);ax.axvline(32,color='.6',ls='--');ax.axvline(34.840285,color='r',ls=':')
  fig.tight_layout();fig.savefig(out/f'{name}.png',dpi=160);pdf.savefig(fig);plt.close(fig)
 fig,axs=plt.subplots(3,1,figsize=(12,9),sharex=True)
 for j,k in enumerate('XYZ'):
  for mode in ['legacy','uniform']:axs[j].plot(t,fields([mode+'_'+k])[:,0]*1000,label=mode)
  axs[j].set_ylabel(k+' correction mm/step');axs[j].legend()
 save(fig,'XYZ_correction')
 fig,axs=plt.subplots(2,1,figsize=(12,7),sharex=True)
 for mode in data:axs[0].plot(t,data[mode]['direction_angle'],label=mode)
 axs[0].set_ylabel('Angle vs raw DLS (deg)');axs[0].legend()
 for i,k in enumerate(['rate','headroom','selected']):axs[1].plot(t,sc[:,i],label=k)
 axs[1].set_ylabel('Scalar');axs[1].legend();save(fig,'direction_and_constraints')
 fig,axs=plt.subplots(7,1,figsize=(12,14),sharex=True)
 for j,ax in enumerate(axs):
  for mode in ['legacy','uniform']:ax.plot(t,group(mode+'_correction')[:,j],label=mode)
  ax.set_ylabel(f'J{j+1} rad');ax.legend(fontsize=7)
 save(fig,'correction_trends',False)
 fig,axs=plt.subplots(7,1,figsize=(12,14),sharex=True)
 for j,ax in enumerate(axs):
  for mode in ['legacy','uniform']:ax.plot(t,group(mode+'_increment')[:,j],label=mode)
  ax.set_ylabel(f'J{j+1} rad/step');ax.legend(fontsize=7)
 save(fig,'joint_increments')
print(json.dumps(summary,indent=2))
