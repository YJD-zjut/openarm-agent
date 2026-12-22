"""Offline only. Reuse R04 placement metrics on measured R04F task windows."""
import json
from pathlib import Path
from hashlib import sha256
from r04b_tasks_score import motion
from rua_r05.task_evidence import window
from rua_r05.signal_history import check,one
from r01_a11_score import SIDE


def placement(rows, body):
    """Relabel only the two fields read by motion; preserve the raw scene."""
    check(body in (19,21),'unsupported R04F binding')
    other=40-body
    def remap(b):
        return 19 if b==body else 21 if b==other else b
    bound=[dict(r,objects={'19':r['objects'][str(body)],'21':r['objects'][str(other)]},
                fingers=[[g,remap(b),ok] for g,b,ok in r['fingers']]) for r in rows]
    check(rows[0]['terminal'],'start must be measured')
    out=motion(bound)
    free=[r['objects']['19']['clearance'] for r in bound
          if not r['objects']['19']['links'] and r['objects']['19']['clearance']>0
          and {SIDE[g] for g,b,ok in r['fingers'] if b==19 and ok}=={0,1}]
    return dict(out,body=body,neighbor=other,start_s=rows[0]['time'],end_s=rows[-1]['time'],
        terminal_sample=rows[-1]['terminal'],max_free_clearance_m=max(free,default=None),
        object_contact_samples=sum(other in r['objects'][str(body)]['links'] for r in rows),
        last_links=rows[-1]['objects'][str(body)]['links'])


def evaluate(root):
    root=Path(root)
    ledger=one(root.glob('?'*32+'.jsonl'))
    data=root/'evaluation/a11.jsonl'
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    check(events[-1]['kind']=='end','unfinished')
    check(one(e for e in events if e['kind']=='r05_config')['scene']=='R04F','scene')
    rows=list(map(json.loads,data.read_bytes().splitlines()))
    start=next(r for r in rows if r['terminal'])['time']
    initial=one(e for e in events if e['kind']=='current_user_task')
    tasks=[initial]+[e for e in events if e['kind']=='research_followup']
    check(len(tasks)<=2,'unexpected goals')
    bounds=[start]
    if len(tasks)==2:
        f=tasks[-1]
        before=events[:events.index(f)]
        states=[e['result']['body'] for e in before if e['kind']=='receipt'
                and (e['result'].get('body') or {}).get('id')==f['state_id']]
        times={b['time'] for b in states}
        times.update(e['state']['time'] for e in before if e['kind']=='sample'
                     and e['state']['id']==f['state_id'])
        bounds.append(one(times))
    bounds.append(rows[-1]['time'])
    outcomes=[]
    for i,t in enumerate(tasks):
        task=(Path(__file__).parent/'protocol'/('R05S005.txt','R05S003.txt')[i]).read_text().strip()
        check(t['task']==task,'unexpected requested task')
        part=window(rows,bounds[i],bounds[i+1])
        outcomes.append(dict(task_id=t['id'],task=task,physical=placement(part,(19,21)[i])))
    return dict(run=root.name,end=events[-1],windows=outcomes,learning_eligibility=None,
                task_success=None,hashes={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest()
                                         for p in (ledger,data)})
if __name__=='__main__':
    import sys
    print(json.dumps(evaluate(sys.argv[1]),indent=2,allow_nan=False))
