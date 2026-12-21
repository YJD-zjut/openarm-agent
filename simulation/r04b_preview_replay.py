"""Read-only archived Panda preview regression, not a live permission or task score."""
from pathlib import Path
from types import SimpleNamespace
import sys,json,hashlib
import numpy as np
from r03g2_test import fake
from r04b_previews import PreviewSet,PoseFeedback
from r03b import signature

def check(p):
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    results=[]
    for i in (23,29,37):
        reply=json.loads((p/f'{i}.response').read_bytes())['choices'][0]
        w=json.loads((p/f'{i+1}.wire').read_bytes())
        ids=[c['id'] for c in reply['message']['tool_calls']]
        sent=[json.loads(m['content']) for m in w['messages'] if m.get('tool_call_id') in ids]
        assert len(sent)==len(ids) and all(x['status']=='not_started' and x['output']['error']=='unsafe concurrent actions' for x in sent)
        j=next(j for j,e in enumerate(events) if e['kind']=='g2_intent' and e['cid']==ids[0])
        sample=next(e for e in reversed(events[:j]) if e['kind']=='sample')
        assert not any(e['kind']=='dispatch' for e in events[events.index(sample):j])
        frame=p/f"{sample['source_index']}.npz"
        with np.load(frame,allow_pickle=False) as z:data=dict(z)
        assert all(hashlib.sha256(data[k].tobytes()).hexdigest()==v for k,v in sample['hashes'].items())
        state=sample['state']
        s=fake()
        s.__class__=PreviewSet
        del s.feedback
        s.records=[]
        s.window46=True
        s.diagnostic=s.unknown=False
        s.snapshot=dict(snapshot_id=sample['snapshot_id'],state_id=state['id'])
        s.arm=SimpleNamespace(run=p,data=data)
        s.current=lambda:state
        s.plans={};s.bindings={}
        before=signature(state,data)
        old=PoseFeedback.parse_calls(s,reply,s.snapshot,spatial=True)
        assert all(n=='invalid_batch' for _,n,_ in old)
        batch=s.parse_calls(reply,s.snapshot,spatial=True)
        if i==29:
            assert batch==old
            results.append(dict(turn=i,refresh_mixed_rejected=True))
            continue
        assert [cid for cid,_,_ in batch]==ids
        assert all(n in ('preview_move','hand_geometry') for _,n,_ in batch)
        out=[s.actor(*item) for item in batch]
        assert all(r['status']=='read' and not r.get('execution') for r in out)
        assert len(s.plans)==len(s.bindings)==sum(n=='preview_move' for _,n,_ in batch)
        assert set(s.bindings.values())=={before} and before==signature(state,data)
        s.log.begin.assert_not_called()
        results.append(dict(turn=i,sample=sample['snapshot_id'],calls=ids,
                            references=list(s.plans),screen=[r.get('preview_scope') for r in out]))
    return results

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps(check(Path(sys.argv[1])),indent=2))
