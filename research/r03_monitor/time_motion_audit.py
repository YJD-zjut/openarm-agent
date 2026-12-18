"""Read-only finite-difference telemetry and actual clock accounting."""
import gzip,json,math,sys
from pathlib import Path
r=Path(sys.argv[1]);out={}
for tag in ('C15','C17-old','C17-pd'):
 x=[json.loads(l) for l in gzip.open(r/tag/'a11.jsonl.gz')]
 tail=[i for i,a in enumerate(x) if a['terminal']][-2]
 a,b=x[tail-1:tail+1];dt=b['time']-a['time'];assert abs(dt-.002)<1e-9
 vel=[(v-u)/dt for u,v in zip(a['tcp'],b['tcp'])]
 out[tag]={'tcp_backward_difference_m_s':vel,'interval_s':dt,'time':b['time'],'source':'two adjacent preintegration/terminal position samples; not instantaneous Jacobian or external tracking'}
for tag in ('C12b-D0','C12b-D1','C12b-D2'):
 rows=[json.loads(l) for l in (r/tag/'clock.jsonl').open()];inputs=[x for x in rows if x['kind']=='input'];lag=[(x['ns']-x['due_ns'])/1e6 for x in inputs]
 assert all(inputs[i]['step']<inputs[i+1]['step'] for i in range(len(inputs)-1))
 gaps=[(b['ns']-a['ns'])/1e6 for a,b in zip(inputs,inputs[1:])]
 out[tag]={'clock_input_count':len(inputs),'max_lag_ms':max(lag) if lag else None,'largest_observed_input_gap_ms':max(gaps) if gaps else None,'scope':'actual host input timestamps; not proof of ideal real-time simulation or task-level Duplex benefit'}
print(json.dumps(out,indent=2))
