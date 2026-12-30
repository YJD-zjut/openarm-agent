"""Recompute from frozen inputs, without evaluator data."""
import json,sys,hashlib
from pathlib import Path
import numpy as np
from rua_r08.palm_hint import explain

def audit(p,online):
    ev=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).open()))
    assert ev[-1]['kind']=='end'
    delivered={e['wire'] for e in ev if e['kind']=='delivery' and e['accepted_response']}
    out={};missing=[]
    for e in ev:
        if e['kind']=='sample':snap=e
        if e['kind']=='palm_hint_missing':missing.append(e)
        if e['kind']=='workspace_plan':
            rec=e['record']
            pred=rec['prediction']
            if pred['end'] is None or not pred['peak']['palm']:continue
            assert rec['snapshot']==snap['snapshot_id'] and rec['state']==snap['state']['id']
            with np.load(p/f"{snap['source_index']}.npz",allow_pickle=False) as z:
                hint=explain(p/'actual.xml',z,e['joints'],pred)
            out[rec['ref']]=dict(hint=hint,received=[])
        if e['kind']=='preflight' and online:
            raw=(p/f"{e['turn']}.wire").read_bytes()
            assert hashlib.sha256(raw).hexdigest()==e['wire'] and e['wire'] in delivered
            for msg in json.loads(raw)['messages']:
                if msg['role']=='tool' and 'palm_sources' in msg['content']:
                    v=json.loads(msg['content'])
                    if 'palm_sources' not in v:continue
                    row=out[v['ref']]
                    assert row['hint']==v['palm_sources']
                    row['received'].append(e['turn'])
    return dict(run=p.name,plans=out,missing=missing,cost_s=sum(e['seconds'] for e in ev if e['kind']=='palm_hint'))

if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1]),'--online' in sys.argv),indent=2))
