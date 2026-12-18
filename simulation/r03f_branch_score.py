"""Audit extra decision opportunities without scoring a replay as autonomous."""
import json,sys
from r03f_evidence import root,events
from r03f_phases import phases
from r03f_opportunity import PARENT,EXTRA
from r03e_wire import audit

def check(tag):
    e=events(tag)
    parent={'FS37':PARENT,'FS47':'FS46'}[tag]
    base=events(parent)
    match,=[x for x in e if x['kind']=='matched_prefix']
    cut=e.index(match)
    before=e[:cut]
    after=e[cut+1:]
    src=root/parent
    assert match['parent']==parent
    dst=root/tag
    path='evaluation/trace.jsonl'
    t=(src/path).read_bytes()
    assert match['steps']==len(t.splitlines())==109 and (dst/path).read_bytes().startswith(t)
    def samples(log):return [(x['state']['steps'],x['hashes']) for x in log if x['kind']=='sample']
    assert samples(before)==samples(base)
    def commands(log):return [x['cmd'] for x in log if x['kind']=='dispatch']
    assert commands(base)==commands(before)
    def decisions(log):return [x for x in log if x['kind']=='decision']
    assert all(x['source']=='replay' for x in decisions(before))
    assert [x['intent']['call_id'] for x in decisions(before)]==[x['intent']['call_id'] for x in decisions(base)]
    first=json.loads((dst/'1.wire.refs').read_bytes())
    msg=[m for m in first['messages'] if m['role']=='tool'][-1]
    req=json.loads(msg['content'])
    assert req['body']['steps']==109
    if tag=='FS47':
        assert req['status']=='read' and match['prior_turns']==26 and match['extra']==4
        assert match['prior_cost']==sum(x['tokens'] for x in audit(parent)['turns'][:26])
        original=json.loads((src/'27.wire.refs').read_bytes())
        def images(w):
            return [c['image_url']['url'] for m in w['messages'] if isinstance(m['content'],list)
                    for c in m['content'] if c['type']=='image_url']
        assert len(images(first))==2 and images(first)==images(original)
        assert any(t['function']['name']=='lower_until_support' for t in first['tools'])
        assert all(x['source']=='self' for x in decisions(after))
    else:
        assert req['physical_feedback']['stop']=='contact_candidate'
    assert any(f['function']['name']=='gripper' for f in first['tools'])
    assert not any(m.get('content')==next(x['text'] for x in base if x['kind']=='answer') for m in first['messages'])
    assert any(x['kind']=='delivery' and x['accepted_response'] and msg['tool_call_id'] in x['receipt_ids'] for x in after)
    stats=audit(tag)
    assert len(stats['turns'])<=(4 if tag=='FS47' else EXTRA) and stats['totals']['tokens']+match['prior_cost']<=320000
    p=phases(tag)
    return dict(mixed=True,prefix=109,extra_steps=stats['steps']-109,extra_requests=len(stats['turns']),
        tokens=stats['totals']['tokens'],source_tokens=match['prior_cost'],
        actions=[(x['source'],x['intent']['name']) for x in decisions(after)],
        actual=p['registered_detail'],unknown=p['unknown'],
        response=[x['text'][:260] for x in after if x['kind']=='answer'])

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps(check(sys.argv[1]),allow_nan=False))
