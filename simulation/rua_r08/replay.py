"""Offline static only. Never pass evaluator state to policy."""
from pathlib import Path
import json,sys
import numpy as np
from rua_r08.relations import compare,endpoint,matching

def replay(root):
    rows=[]
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    assert events[-1]['kind']=='end'
    reads=[]
    for e in events:
        if e['kind']=='sample':
            snap=e
            reads=[]
        if e['kind']=='receipt' and matching(e['result'],snap['state'],snap['snapshot_id']):
            reads.append((e['call_id'],e['result']))
        if e['kind']!='workspace_plan':continue
        rec=e['record']
        assert snap['snapshot_id']==rec['snapshot'] and snap['state']['id']==rec['state']
        pred=rec['prediction']
        if pred['end'] is None:continue
        with np.load(root/f"{snap['source_index']}.npz",allow_pickle=False) as data:
            hand=endpoint(root/'actual.xml',data,e['joints'],pred)
        relation=compare(hand,reads)
        rows.append(dict(ref=rec['ref'],samples=(pred.get('aperture') or {}).get('visible_samples'),
                         relation=relation))
    return rows

if __name__=='__main__':print(json.dumps({Path(r).name:replay(Path(r)) for r in sys.argv[1:]},indent=2))
