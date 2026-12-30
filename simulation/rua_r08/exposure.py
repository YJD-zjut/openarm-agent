"""Separate prior receipt in a wire from a fresh endpoint relation."""
import json,sys
from pathlib import Path
from hashlib import sha256

def audit(root):
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    assert events[-1]['kind']=='end'
    state=None
    original={}
    rows=[]
    for e in events:
        if e['kind']=='sample':state=e['state']['id']
        if e['kind']=='receipt':
            v=e['result']
            if v.get('body'):state=v['body'].get('id')
            if 'visible_pad_intervals' in v:original[e['call_id']]=v
        if e['kind']!='preflight':continue
        t=e['turn']
        raw=(root/f'{t}.wire').read_bytes()
        assert sha256(raw).hexdigest()==e['wire']
        assert any(a['kind']=='delivery' and a['wire']==e['wire'] and a['accepted_response'] for a in events)
        for m in json.loads(raw)['messages']:
            if m['role']!='tool' or m['tool_call_id'] not in original:continue
            r=original[m['tool_call_id']]
            if 'visible_pad_intervals' not in m['content']:continue
            assert json.loads(m['content'])==r
            rows.append([t,r['ref'],r['state']==state])
    return dict(previews=[r['ref'] for r in original.values()],turn_ref_state_match=rows)
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
