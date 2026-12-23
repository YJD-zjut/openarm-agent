"""Closed physical route comparison; no autonomous or safety-generalization claim."""
import hashlib,json,math
from pathlib import Path
from rua_r05.placement_windows import placement
source=Path('runs/55dcfd803a3c432dbf9a158cd9d343e1')
trace=(source/'evaluation/trace.jsonl').read_bytes().splitlines()
audit=[]
for tag in ('R05D151','R05D152'):
 root=Path(Path('runs/r05-jobs',tag,'log').read_text().splitlines()[0])
 ledger=next(root.glob('?'*32+'.jsonl'));events=list(map(json.loads,ledger.read_text().splitlines()));assert events[-1]['kind']=='end'
 actual=(root/'evaluation/trace.jsonl').read_bytes().splitlines();assert actual[:300]==trace[:300]
 controls=list(map(json.loads,(root/'control/audit.jsonl').read_text().splitlines()))
 rows=list(map(json.loads,(root/'evaluation/a11.jsonl').read_text().splitlines()))
 start=next(i for i,r in enumerate(rows) if r['terminal'] and abs(r['time']-15)<1e-8)
 facts=placement(rows[start:],21)
 window=rows[start:]
 delta=[b-a for a,b in zip(window[0]['tcp'],window[-1]['tcp'])]
 withdrawal=dict(tcp_delta_m=delta,tcp_displacement_m=math.sqrt(sum(x*x for x in delta)),
  postrelease_duration_s=window[-1]['time']-window[0]['time'],robot_contact_samples=sum(bool(x['fingers'])for x in window),
  target_final_links=window[-1]['objects']['21']['links'],source='Recorded raw TCP and contact samples; not placement metric requiring a preceding lift.')
 summary=dict(tag=tag,run=root.name,end=events[-1],steps=controls[-1]['end'],prefix_byte_identical=True,
    terminal_actions=[dict(cmd=a['cmd'],receipt=a['receipt'],errors=a['errors'])for a in controls[19:]],
    postrelease_effect=facts,withdrawal_measurement=withdrawal,source_trace_identical=actual==trace,
    source_sha256=hashlib.sha256((source/'evaluation/trace.jsonl').read_bytes()).hexdigest(),
    trace_sha256=hashlib.sha256((root/'evaluation/trace.jsonl').read_bytes()).hexdigest())
 if tag=='R05D151':assert actual==trace and events[-1]['unknown']
 else:assert not events[-1]['unknown'] and not events[-1]['locked'] and all(a['receipt']['status']=='segment_finished' and not a['error'] and not a['errors'] for a in controls)
 audit.append(summary)
print(json.dumps(dict(branches=audit,new_model_generations=0,total_physical_steps=sum(x['steps']for x in audit),
 scope='Developer route counterfactual from byte-identical 300-step prefix. Same protection and final target. Not Agent recovery, general upward rule or universal contact permission.'),indent=2))
