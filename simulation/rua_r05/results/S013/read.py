"""Post-run R04F follow-up, no hidden state sent to the agent."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
from math import dist
import json,sys
from rua_r05.completed_run import collect
from rua_r05.payload_window import audit
from rua_r05.task_evidence import window
from r01_a11_score import SIDE

root=Path(sys.argv[1])
session=collect(root)
phys=audit(root)
events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
rows=list(map(json.loads,(root/'evaluation/a11.jsonl').read_bytes().splitlines()))
rows=window(rows,phys['goal_start'],rows[-1]['time'])
initial=rows[0]['objects']
def mm(r):return 1000*(r['objects']['21']['xyz'][2]-initial['21']['xyz'][2])
def valid(r):
    o=r['objects']['21']
    return not o['links'] and o['clearance']>0 and mm(r)>30 and {SIDE[g] for g,b,ok in r['fingers'] if b==21 and ok}=={0,1}
tail=[]
for r in reversed(rows):
    if not valid(r):break
    tail.append(r)
times=sorted(set(r['time'] for r in tail))
terminal=rows[-1]
phys.update(last_time_s=terminal['time'],terminal_sample=terminal['terminal'],
            terminal_center_rise_mm=mm(terminal),terminal_clearance_mm=1000*terminal['objects']['21']['clearance'],
            final_continuous_recorded_span_s=times[-1]-times[0] if times else None,
            distinct_tail_times=len(times),largest_tail_interval_s=max((b-a for a,b in zip(times,times[1:])),default=None),
            max_prior_translation_mm=max(dist(r['objects']['19']['xyz'],initial['19']['xyz'])*1000 for r in rows),
            prior_table_all=all(1 in r['objects']['19']['links'] for r in rows),
            prior_finger_samples=sum(any(b==19 for g,b,ok in r['fingers']) for r in rows))
receipts=[]
turn=0
for e in events:
    if e['kind']=='preflight':
        turn=e['turn']
        assert session['input_sha256'][f'{turn}.wire']==e['wire']
    if turn<=phys['task']['after_turn']:continue
    if e['kind']=='receipt':
        r=e['result']; b=r.get('body',{})
        receipts.append(dict(turn=turn,status=r['status'],step=b.get('steps'),time=b.get('time'),
                       execution=r.get('execution'),eef=b.get('eef'),checks=b.get('contact_checks')))
    if e['kind']=='answer':
        assert json.loads((root/f'{turn}.response').read_bytes())['choices'][0]['message']['content']==e['text']
phys['receipts']=receipts
phys['scope']='Exact recorded second window through last physical sample. Repeated reads at one sim time add zero hold time. No post-stop continuation inferred.'
for k,v in session['checks'].items():
    if 'result' in v:
        v['fields']=list(v['result'])
        v['result_sha256']=sha256(json.dumps(v.pop('result'),sort_keys=True).encode()).hexdigest()
print(json.dumps(dict(session=session,physical=phys),allow_nan=False,indent=2))
