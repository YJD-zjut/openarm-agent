"""Independently match the original preflight goal and the count of explicit decisions."""
from .exchange_review import audit, out, src, unique
from collections import Counter,defaultdict
import json

def check_links(n):
    tag='R06S%03d'%n
    pack='I01-R06PACK'+('12','34','56','7')[(n-1)//2]
    old=json.loads((src/tag/'exchanges.json').read_bytes())
    new=json.loads((src/'6d058071/simulation/rua_r06/results'/tag/'exchanges.json').read_bytes())
    root=out.parent/pack/tag/old['run']
    ledger,=root.glob('?'*32+'.jsonl')
    events=[json.loads(x) for x in ledger.read_bytes().splitlines()]
    before=unique(old['exchanges'],'call_id')
    after=unique(new['exchanges'],'call_id')
    assert before.keys()==after.keys() and new['run']==old['run'] and new['terminal']==events[-1]
    assert new['unresolved_delivery']==old['unresolved_delivery']==[]
    goal=None
    count=Counter()
    active={}
    decisions=defaultdict(list)
    for e in events:
        if e['kind'] in ('current_user_task','research_followup'):
            goal=e['id']
        if e['kind']=='preflight':
            assert e['turn'] not in active
            active[e['turn']]=goal
        if e['kind']=='decision':
            decisions[e['intent'].get('call_id')].append(e['id'])
    for cid,record in after.items():
        row=dict(record)
        assert row.pop('active_goal_at_request')==active[row['turn']]
        kind=row.pop('decision_record')
        assert kind=={0:'not_recorded',1:'unique'}.get(len(decisions[cid]),'ambiguous')
        assert row['decision']==(decisions[cid][0] if kind=='unique' else None)
        assert row==before[cid]
        count[kind]+=1
    evidence=audit(n,pack)
    return dict(run=old['run'],items=len(after),dispatches=evidence['dispatches'],links=count,
                distinct_goals=len(set(active.values())),null_context=sum(active[x['turn']] is None for x in after.values()))

if __name__=='__main__':
    result=[check_links(n) for n in range(1,8)]
    (out/'links.json').write_text(json.dumps(result,indent=2))
