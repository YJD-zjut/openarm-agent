"""Check opportunities on actual observed wires. A later stop need not be a better stop."""
import json,sys
from r03f_free import EXTENDED,Longer,FORMATTED,RETAINED
from r03f_evidence import root,events
from r03f_score import measure
from r03f_access import access
from r03e_wire import audit
from r03f_agent import RULE

def opening(tag,slots):
    w=json.loads((root/tag/'1.wire.refs').read_bytes())
    h=w['messages'][0]
    expected=RULE.replace('20',str(slots))
    assert h['content'].count(expected)==1
    h['content']=h['content'].replace(expected,RULE)
    msg=w['messages'][2]['content'][0]
    data=json.loads(msg['text'])
    snap=data['snapshot']
    assert snap.pop('state_id')==data['body'].pop('id')
    assert snap.pop('snapshot_id')
    msg['text']=data
    return w

def analyze(tag,slots):
    out=measure(tag)
    ev=events(tag)
    turns=audit(tag)['turns']
    assert not any(e['kind']=='matched_prefix' for e in ev)
    assert all(e['source']=='self' for e in ev if e['kind']=='decision')
    files=json.loads((root/tag/'files.json').read_bytes())
    received={e['wire'] for e in ev if e['kind']=='delivery' and e['accepted_response']}
    assert 0<len(turns)<=slots+1
    by_id={e['call_id']:e['result']['status'] for e in ev if e['kind']=='receipt'}
    batches=[]
    for i,t in enumerate(turns,1):
        assert i==t['turn'] and files[f'{i}.wire'] in received
        assert (i<=slots)==bool(t['tool_count'])
        response=json.loads((root/tag/f'{i}.response').read_bytes())
        calls=response['choices'][0]['message'].get('tool_calls') or []
        if len(calls)>1:
            batches.append(dict(turn=i,status=[by_id.get(c['id']) for c in calls]))
    out['batches']=batches
    out['after20']=[(t['turn'],[c['name'] for c in t['calls']]) for t in turns[20:]]
    out['direct']=access(tag)
    out['answers']=[dict(text=e['text'],report_only=e.get('report_only',False)) for e in ev if e['kind']=='answer']
    return out

def compare(tag):
    base={**EXTENDED,**FORMATTED,**RETAINED}[tag]
    slots=Longer.decision_slots if tag in FORMATTED or tag in RETAINED else 20
    assert opening(tag,Longer.decision_slots)==opening(base,slots)
    a,b=analyze(base,slots),analyze(tag,Longer.decision_slots)
    def cmds(k):return [e['cmd'] for e in events(k) if e['kind']=='dispatch']
    u,v=cmds(base),cmds(tag)
    common=next((i for i,(x,y) in enumerate(zip(u,v)) if x!=y),min(len(u),len(v)))
    return dict(matched_opening_except_ids_and_slots=True,common_initial_commands=common,
                command_counts=[len(u),len(v)],runs={base:a,tag:b})
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for tag in sys.argv[1:]:print(json.dumps(compare(tag),ensure_ascii=False,allow_nan=False))
