"""Temporal physical milestones, not a replacement for the final S029 score."""
import hashlib,json
from pathlib import Path
from rua_r05.placement_windows import placement
r=Path('runs/82a0586f941b40f5b920596fb03d7b9a')
raw=(r/'evaluation/a11.jsonl').read_bytes();rows=list(map(json.loads,raw.splitlines()))
controls=list(map(json.loads,(r/'control/audit.jsonl').read_bytes().splitlines()))
def end(step):return next(i for i,x in enumerate(rows)if x['terminal']and abs(x['time']-step*.05)<1e-8)
init=end(10);yellow_end=end(146)
metrics=[]
for body,start,stop,label in [(19,init,yellow_end,'first task final physical boundary'),(21,yellow_end,end(307),'first blue release and withdrawal'),(21,yellow_end,end(421),'second blue release and withdrawal'),(21,yellow_end,end(511),'third blue release interrupted')]:
 selected=rows[start:stop+1];m=placement(selected,body)
 metrics.append(dict(label=label,start_index=start,end_index=stop,start_s=selected[0]['time'],end_s=selected[-1]['time'],body=body,physical=m))
first_completed=[a for a in controls if a['end']<=307]
assert all(a['receipt']['status']=='segment_finished'and not a['error']and not a['errors']for a in first_completed)
assert len([a for a in controls if a['action']=='close'and a['start']>=307])==2
print(json.dumps(dict(run=r.name,source_contact_sha256=hashlib.sha256(raw).hexdigest(),
 source_trace_sha256=hashlib.sha256((r/'evaluation/trace.jsonl').read_bytes()).hexdigest(),milestones=metrics,
 confirmed_control_boundaries_through_307=True,later_blue_regrasp_count=2,
 model_generations=0,physical_steps=0,scope='Retrospective physical milestones and subsequent actions, NOT final episode scoring, model intent diagnosis, autonomous stopping or general ability.'),indent=2))
