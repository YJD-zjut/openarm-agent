"""Post hoc only. Compare accepted compressed messages with reconstructed user turns."""
from hashlib import sha256
import json, sys
from pathlib import Path
from rua_r05.goal_delivery import audit
from rua_r05.signal_history import one

def inspect(root):
    report=audit(root)
    ledger=one(root.glob('?'*32+'.jsonl'))
    raw=ledger.read_bytes()
    assert sha256(raw).hexdigest()==report['digest']
    events=list(map(json.loads,raw.splitlines()))
    assert events[-1]['kind']=='end'
    pre=[i for i,e in enumerate(events) if e['kind']=='preflight']
    follow={e['after_turn']+1:e for e in events if e['kind']=='research_followup'}
    history=[]
    user_index=None
    compressed=[]
    marked=[]
    prior=[]
    missing=[]
    by_turn=[]
    for j,pos in enumerate(pre):
        e=events[pos]
        n=e['turn']
        segment=events[pos+1:pre[j+1] if j+1<len(pre) else len(events)]
        receipt=one(x for x in segment if x['kind']=='delivery' and x['wire']==e['wire'])
        assert receipt['accepted_response'] is True
        ms=json.loads((root/f'{n}.wire').read_bytes())['messages']
        last=max((i for i,m in enumerate(ms) if m['role']=='assistant'),default=None)
        if n==1:
            history.extend(ms)
        else:
            assert last is not None
            suffix=ms[last:]
            previous=json.loads((root/f'{n-1}.response').read_bytes())['choices'][0]['message']
            assert suffix[0].get('tool_calls')==previous.get('tool_calls')
            if n in follow:
                assert not previous.get('tool_calls') and previous['content']==suffix[0]['content']
                assert suffix[1]==dict(role='user',content=follow[n]['task'])
                user_index=len(history)+1
            history.extend(suffix)
        text=ms[2].get('content')
        if not isinstance(text,str):
            continue
        if text.startswith('Historical directory only.'):
            prior.append(n)
            continue
        if not text.startswith('Historical references (not active instructions).'):
            continue
        refs=json.JSONDecoder().raw_decode(text.partition('record. ')[2])[0]
        boundaries=[]
        for ref in refs:
            idx=ref['index']
            if 'historical_boundary_only' in ref:
                source=json.loads(history[idx]['content'])
                assert history[idx]['role']=='tool' and ref['execution']==source['execution']
                boundaries.append(idx)
        notes=[s for s in text.splitlines() if s.startswith('Active goal received at original message index ')]
        if user_index is None or n in follow:
            assert not notes
            continue
        compressed.append(n)
        if not notes:
            missing.append(n)
            continue
        assert notes==[f'Active goal received at original message index {user_index}. Earlier records predate it.']
        marked.append(n)
        by_turn.append(dict(turn=n,user_index=user_index,before=sum(i<user_index for i in boundaries),
                            after=sum(i>user_index for i in boundaries),delivery=receipt['id']))
    return dict(run=root.name,ledger=report['digest'],accepted=len(pre),handoffs=list(follow),
                compressed_after_handoff=compressed,annotated=marked,no_marker=missing,
                directory_only=prior,verified_indices=by_turn,
                scope='Chronology and accepted inputs, not proof of use, success, physical causality or training eligibility.')

if __name__=='__main__':
    print(json.dumps(inspect(Path(sys.argv[1])),indent=2))
