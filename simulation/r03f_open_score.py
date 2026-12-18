"""Offline FS55. Compare the initial wire modulo only identity and budget text."""
import json
from r03f_open import OPEN
from r03f_agent import RULE
from r03f_evidence import root,events
from r03f_access import access
from r03e_wire import audit
from r03f_score import measure

def first(t,description):
    w=json.loads((root/t/'1.wire.refs').read_bytes())
    system=w['messages'][0]
    assert system['content'].count(description)==1
    system['content']=system['content'].replace(description,'')
    meta=w['messages'][2]['content'][0]
    data=json.loads(meta['text'])
    assert data['snapshot'].pop('state_id')==data['body'].pop('id')
    assert data['snapshot'].pop('snapshot_id')
    meta['text']=data
    return w

def readout():
    t='FS55'
    assert first(t,OPEN)==first('FS46',RULE.replace('20','26'))
    log=events(t)
    assert not any(e['kind']=='matched_prefix' or e.get('report_only') for e in log)
    assert all(e['source']=='self' for e in log if e['kind']=='decision')
    sent={e['wire'] for e in log if e['kind']=='delivery' and e['accepted_response']}
    hashes=json.loads((root/t/'files.json').read_bytes())
    turns=audit(t)['turns']
    for i,r in enumerate(turns,1):
        assert r['turn']==i and hashes[f'{i}.wire'] in sent and r['tool_count']
        w=json.loads((root/t/f'{i}.wire.refs').read_bytes())
        assert OPEN in w['messages'][0]['content']
    result=measure(t)
    result.update(turns=turns,access=access(t),answer=[e['text'] for e in log if e['kind']=='answer'])
    samples=[e['hashes'] for e in log if e['kind']=='sample']
    result['last_two_samples_equal']=samples[-1]==samples[-2]
    result['prefix_cost']={}
    for n in (20,26,30,34,35,36,44):
        result['prefix_cost'][n]={k:sum(row[k] for row in turns[:n]) for k in ('tokens','infer_ms')}
    result['old_token_reservation_first_refusal']=next((e['turn'] for e in log
        if e['kind']=='preflight' and e['spent']+e['expected']+4096>320000),None)
    return result

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps(readout(),indent=2,allow_nan=False))
