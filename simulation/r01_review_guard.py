"""Read-only scoring, run after all branch processes exit."""
import json,gzip,numpy as np
from pathlib import Path
from r01_lift_score import audit
from r01_guardlab import classify
root=Path('../../R01/guard/release')
assert classify('gripper0_leftfinger',True,'close',False)=='compatible'
assert classify('gripper0_leftfinger',False,'close',False)=='unknown'
assert classify('gripper0_leftfinger',True,'descent',False)=='unknown'
assert classify('gripper0_leftfinger',True,'close',True)=='unknown'
assert classify('gripper0_right_gripper',True,'close',False)=='abnormal'
assert classify('gripper0_unmapped',True,'close',False)=='unknown'
total=0;elapsed=0
for p in sorted(root.glob('????-?-*.json')):
    d=json.loads(p.read_text());total+=d['steps'];elapsed+=d['elapsed']
    bad=[x for x in d['events'] if x[3]!='compatible']
    print(p.stem,d['steps'],d['status'],bad[0][:4] if bad else '-',d['goal'])
    if p.stem.endswith('retry') or p.stem.startswith('3501-0-2'):
        with gzip.open(p.with_suffix('.gz')) as f:trace=json.load(f)
        meta=dict(run=p.stem,key=int(p.stem[:4]),steps=len(trace),stop='complete' if d['status']=='completed' else d['status'])
        if meta['stop']=='complete':meta['after']=len(trace)-12
        result=audit(meta,trace)
        (root/('score'+p.stem+'.json')).write_text(json.dumps(result))
        for k,v in result['scores'].items():print(k,v['valid'],v['last'])
    if p.stem=='3501-0-000':
        old=json.loads(Path('../../R01/lift08/release/3501-0.json').read_text())
        src=list(map(json.loads,(Path('runs')/old['run']/'evaluation/trace.jsonl').read_text().splitlines()))
        with gzip.open(p.with_suffix('.gz')) as f:trace=json.load(f)
        print('original_match',all(a['state']==b['state'] for a,b in zip(trace,src)))
print(total,elapsed)
