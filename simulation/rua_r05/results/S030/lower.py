"""Offline per-execution comparison, never use evaluator state as model input."""
from pathlib import Path
import json,sys
from rua_r05.ordered_placements import evaluate
from rua_r05.signal_history import one
from r01_a11_score import SIDE

def inspect(root):
    score=evaluate(root)
    targets={w['task_id']:str(w['body']) for w in score['windows']}
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    samples={}
    for row in map(json.loads,open(root/'evaluation/a11.jsonl')):
        samples.setdefault(row['key'][0],[]).append(row)
    results=[]
    for event in events:
        if event['kind'] in ('current_user_task','research_followup'):
            target=targets[event['id']]
        if event['kind']=='preflight':
            turn=event['turn']
        if event['kind']!='receipt':continue
        r=event['result']
        f=r.get('physical_feedback') or {}
        req=f.get('request',{})
        if req.get('name')!='lower_until_support':continue
        rows=samples[r['execution']]
        last=rows[-1]
        b=r['body']
        assert last['time']==b['time']==f['end_s'] and last['terminal']
        obj=last['objects'][target]
        results.append(dict(turn=turn,execution=r['execution'],target=target,status=r['status'],
            stop=f['stop'],step=b['steps'],z_requested=req['args']['xyz_m'][2],
            z_tcp=b['eef'][2],z_center=obj['xyz'][2],clearance=obj['clearance'],
            feedback=b['contact_checks'],table_samples=sum(1 in a['objects'][target]['links'] for a in rows),
            samples=len(rows),terminal_table_contact=1 in obj['links'],
            terminal_opposed={SIDE[g] for g,body,ok in last['fingers'] if str(body)==target and ok}=={0,1}))
    return dict(run=root.name,attempts=results,scope='Simulated target geometry and contact at recorded boundaries, not continuous load or intent.')
if __name__=='__main__':
    print(json.dumps(inspect(Path(sys.argv[1])),indent=2))
