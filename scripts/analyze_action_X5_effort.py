#!/usr/bin/env python3
"""Offline CAN-only effort audit. Host MIT formula is an estimate, not measured torque."""
import csv,json,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/action_readiness_20261113/effort_audit';OUT.mkdir(exist_ok=True)
raw=ROOT/'logs/action_X5_guard_20261113_01/receiver/raw_can.jsonl';source=ROOT/'logs/action_X5_closed_20261113_01.csv';ros=list(csv.DictReader(source.open()));tr=np.array([float(x['elapsed_s']) for x in ros]);origin=int(np.median(np.array([int(x['wall_ns'])-int(float(x['elapsed_s'])*1e9) for x in ros],dtype=np.int64)))
streams={(kind,j):[] for kind in ['command','actual'] for j in range(1,8)}
for line in raw.open():
 r=json.loads(line);key=(r.get('kind'),r.get('joint'))
 if key in streams:streams[key].append((r['kernel_realtime_ns'],r['decoded']))
all_data={};metrics={};events={}
def summary(d,mask):
 ix=np.flatnonzero(mask)
 if not len(ix):return None
 return {'start_s':float(d['t'][ix[0]]),'end_s':float(d['t'][ix[-1]]),'samples':len(ix),'actual_span_deg':float(np.degrees(np.ptp(d['q'][mask]))),'wire_delta_deg':float(np.degrees(d['wire'][ix[-1]]-d['wire'][ix[0]])),'actual_delta_deg':float(np.degrees(d['q'][ix[-1]]-d['q'][ix[0]])),'error_deg_mean':float(np.degrees(d['wire'][mask]-d['q'][mask]).mean()),**{k+'_range':[float(d[k][mask].min()),float(d[k][mask].max())] for k in ['P','D','ff','estimated','effort','v']},'effort_mean':float(d['effort'][mask].mean()),'estimated_mean':float(d['estimated'][mask].mean()),'estimate_feedback_MAE':float(np.mean(abs(d['estimated'][mask]-d['effort'][mask])))}
with PdfPages(OUT/'effort_diagnosis.pdf') as pdf:
 for j in range(1,8):
  cs=sorted(streams['command',j]);ac=sorted(streams['actual',j]);ct=np.array([x[0] for x in cs],dtype=np.int64);at=np.array([x[0] for x in ac],dtype=np.int64);ci=np.searchsorted(ct,at,side='right')-1;valid=ci>=0;at=at[valid];ar=[x[1] for k,x in enumerate(ac) if valid[k]];ci=ci[valid];cr=[cs[k][1] for k in ci]
  d={'t':(at-origin)/1e9,'q':np.array([x['q'] for x in ar]),'wire':np.array([x['q'] for x in cr]),'v':np.array([x['v'] for x in ar]),'effort':np.array([x['effort'] for x in ar]),'ff':np.array([x['ff'] for x in cr]),'vref':np.array([x['v'] for x in cr]),'age_ms':(at-ct[ci])/1e6}
  d['P']=np.array([x['kp'] for x in cr])*(d['wire']-d['q']);d['D']=np.array([x['kd'] for x in cr])*(d['vref']-d['v']);d['estimated']=d['P']+d['D']+d['ff'];all_data[j]=d
  phases={}
  for name,lo,hi in [('initial_hold',10,12),('X_out',12,16),('out_hold',20,28),('return',28,32),('last_active_hold',34,tr[-1]),('post_stop_hold',tr[-1]+1,tr[-1]+11)]:phases[name]=summary(d,(d['t']>=lo)&(d['t']<hi)&(d['age_ms']<20))
  m=(d['t']>=10)&(d['t']<=tr[-1])&(d['age_ms']<20);est=d['estimated'][m];eff=d['effort'][m];shift=[]
  for lag in np.arange(-.05,.05001,.005):
   # Compare effort(t) with estimate(t-lag). Alignment sensitivity, not firmware delay ID.
   pred=np.interp(d['t'][m]-lag,d['t'],d['estimated']);shift.append([float(lag),float(np.mean(abs(eff-pred)))])
  metrics[f'J{j}']={'phases':phases,'estimate_vs_feedback_MAE':float(np.mean(abs(est-eff))),'estimate_vs_feedback_correlation':float(np.corrcoef(est,eff)[0,1]),'age_ms_max':float(d['age_ms'][m].max()),'lag_sensitivity_MAE':shift,'feedback_units_not_independently_calibrated':True}
  event={}
  for name,lo,hi in [('out',12,16),('return',28,32)]:
   baseline=np.median(d['q'][(d['t']>=lo)&(d['t']<lo+.2)]);ids=np.flatnonzero((d['t']>=lo)&(d['t']<hi));cross=[]
   for i in ids:
    if i+2<len(d['q']) and np.all(abs(d['q'][i:i+3]-baseline)>=np.radians(.1)):cross.append(i)
   if cross:
    i=cross[0];tm=d['t'][i];event[name]={'threshold_deg':.1,'consecutive_feedback_samples':3,'first_cross_s':float(tm),'baseline_q_deg':float(np.degrees(baseline)),'before_response':summary(d,(d['t']>=lo+.2)&(d['t']<tm-.1)),'pre_0p4s':summary(d,(d['t']>=tm-.5)&(d['t']<tm-.1)),'post_0p4s':summary(d,(d['t']>=tm+.1)&(d['t']<tm+.5))}
   else:event[name]={'first_cross_s':None,'reason':'not crossed before phase end'}
  events[f'J{j}']=event
  with (OUT/f'J{j}_aligned.csv').open('w') as f:
   keys=list(d);w=csv.writer(f,lineterminator='\n');w.writerow(keys);w.writerows(zip(*(d[k] for k in keys)))
  fig,axs=plt.subplots(3,1,figsize=(12,9),sharex=True)
  axs[0].plot(d['t'],np.degrees(d['wire']),label='last CAN command');axs[0].plot(d['t'],np.degrees(d['q']),label='feedback');axs[0].set_ylabel('deg')
  for key in ['P','D','ff','estimated','effort']:axs[1].plot(d['t'],d[key],lw=.8,label=key)
  axs[1].set_ylabel('SDK torque units')
  axs[2].plot(d['t'],d['v'],label='feedback velocity');axs[2].set_ylabel('rad/s')
  for ax in axs:ax.set_xlim(10,42);ax.grid(alpha=.25);ax.legend(fontsize=8,ncol=5);[ax.axvline(x,color='.7',lw=.6) for x in [12,16,28,32]]
  fig.suptitle(f'J{j}: nominal host MIT effort vs reported effort (not calibrated torque)');fig.tight_layout();pdf.savefig(fig)
  if j in [1,4,7]:fig.savefig(OUT/f'J{j}_effort.png',dpi=160)
  plt.close(fig)
# Exact peak context from actual CAN feedback nearest the observed FK event time.
peakt=31.560836067;d=all_data[4];i=np.argmin(abs(d['t']-peakt));peak={k:float(d[k][i]) for k in d};metrics['J4_peak_context']=peak
# Check whether the encoded feedback reaches TMAX; not an internal-current-limit test.
metrics['range_check']={f'J{j}':{'feedback_abs_max':float(abs(all_data[j]['effort']).max()),'host_estimate_abs_max':float(abs(all_data[j]['estimated']).max()),'codec_TMAX':54 if j<=2 else 28 if j<=4 else 10,'reaches_codec_TMAX':bool(np.any(abs(all_data[j]['effort'])>=(54 if j<=2 else 28 if j<=4 else 10)-1e-6))} for j in range(1,8)}
(OUT/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n');(OUT/'response_events.json').write_text(json.dumps(events,indent=2)+'\n');(OUT/'manifest.json').write_text(json.dumps({'offline_only':True,'motor_commands_sent':0,'formula':'kp*(last_sent_q-feedback_q) + kd*(last_sent_v-feedback_v) + sent_ff','hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [raw,source,Path(__file__)]}},indent=2)+'\n')
print(json.dumps({'J4':metrics['J4'],'J4_events':events['J4'],'peak':peak,'ranges':metrics['range_check']},indent=2))
