"""Offline only, audit actual wire, open worker, independent placement and stops."""
import json,sys
from pathlib import Path
from r03f_evidence import store,events,root
from r03f_open import OPEN
from r03f_free import CASES
from r03e_wire import audit
from r03f_score import measure
from r03f_access import access
from r03g_open import CASES as SCENES

def review(t):
    d=root/t
    log=events(t)
    m=json.loads((d/'re_window.json').read_bytes())
    assert m['open_steps'] and m['ignore_done']
    assert not any(e['kind']=='matched_prefix' or e.get('report_only') for e in log)
    assert all(e['source']=='self' for e in log if e['kind']=='decision')
    stamps=[e for e in log if e['kind']=='free_transfer_config']
    assert len(stamps)==1 and all(stamps[0][k] is None for k in ['decision_cap','cumulative_token_cap','session_seconds','step_cap'])
    sent={e['wire'] for e in log if e['kind']=='delivery' and e['accepted_response']}
    hashes=json.loads((d/'files.json').read_bytes())
    turns=audit(t)['turns']
    for i,r in enumerate(turns,1):
        assert r['turn']==i and hashes[f'{i}.wire'] in sent and r['tool_count']
        w=json.loads((d/f'{i}.wire.refs').read_bytes())
        assert OPEN in w['messages'][0]['content']
        if i==1:assert json.loads(w['messages'][2]['content'][0]['text'])['body']['remaining_actor_steps'] is None
    CASES[t]=(SCENES[t][0],'paced')
    result=measure(t)
    result.update(turns=turns,access=access(t),worker=m,answer=[e['text'] for e in log if e['kind']=='answer'],
                  dispatches=sum(e['kind']=='dispatch' for e in log))
    return result

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    t=sys.argv[1]
    if len(sys.argv)>2:
        store(Path(sys.argv[2])/t)
    if t in SCENES:
        result=review(t)
        (root/(t+'-review.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
        print({k:result[k] for k in ['steps','requests','cost','termination','physical','registered','dispatches']})
