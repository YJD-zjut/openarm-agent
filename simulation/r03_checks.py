"""H10-LT/CR, T15-A local effect links. Offline, fail on unmatched delegation."""
from r02e_audit import verify,rows
from pathlib import Path
import json,sys,collections
root=Path('r03_data')
def check(name):
    p=root/name
    verify(p)
    log=list(rows(next(p.glob('?'*32+'.jsonl'))))
    data=json.loads((root/(name+'.json')).read_bytes())
    assert len(list(rows(p/'evaluation/trace.jsonl')))==data['steps']
    plans={}
    exits=[]
    for e in log:
        if e['kind']=='workspace_plan':
            rec=e['record']
            plans[rec['ref']]=rec
        if e['kind']=='workspace_request' and e['tool']=='execute_plan':
            rec=plans[e['args']['ref']]
            cid=e['call_id']
            d=next(x for x in log if x['kind']=='decision' and x['intent'].get('call_id')==cid)
            ack=next(x['result'] for x in log if x['kind']=='receipt' and x['call_id']==cid)
            if ack['status']!='not_started':
                assert d['intent']['args']==rec['args'] and e['state_id']==rec['state']
                dispatch=next(x for x in log if x['kind']=='dispatch' and x['execution']==ack['execution'])
                assert dispatch['cmd']==rec['prediction']['target']
            exits.append([rec['ref'],ack['status']])
    print(name,data['steps'],data['requests'],data['tokens'],data['verdict'],data['stop'][:22],
          [(k,v['prediction']['peak']['palm']) for k,v in plans.items()],exits,
          collections.Counter(x['coverage'] for x in data['core']['records']))
if __name__=='__main__':
    for n in sys.argv[1:]:check(n)
