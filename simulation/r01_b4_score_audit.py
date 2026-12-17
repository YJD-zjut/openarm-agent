"""Read archived K1W evidence, audit scoring counterfactuals without rollout."""
from copy import deepcopy
from pathlib import Path
from r01_a11_score import evidence, assess, extension

p=Path('../../R01/a11-attempt-K1W').read_text().splitlines()[-1]
rows=evidence(Path(p)/'evaluation',88)
# Preserve official evaluator's initial reset terminal boundary.
start=next(i for i,r in enumerate(rows) if r['terminal'] and r['key'][0]=='init')
h=rows[start:]
base,tail=h[:-126],h[-126:]
assert assess(base,'19')['reason']=='eligible'
assert extension(base[-1],tail,'19')=='short_hold'
assert assess(base,'21')['reason']=='non_target_lift'
for mode in ('supported','no_contact','no_clearance','no_comotion'):
    x=deepcopy(base)
    if mode=='supported': x[-1]['objects']['19']['links']=['counterfactual']
    if mode=='no_contact': x[-1]['facts']['opposed_recent']=False
    if mode=='no_clearance': x[-1]['objects']['19']['clearance']=0.
    if mode=='no_comotion':
        for row in x: row['action']='not_carry'
    result=assess(x,'19')['reason']
    assert result!='eligible',(mode,result)
    print(mode,result)
print('historical K1W target eligible and 0.25s hold; wrong-target and four synthetic negatives PASS')
