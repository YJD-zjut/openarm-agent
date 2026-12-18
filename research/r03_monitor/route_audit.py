"""Independent exact-prefix/nominal-target/actual-receipt comparison."""
import json,sys,math
from pathlib import Path
r=Path(sys.argv[1])
def read(n):
 p=r/n
 return (p/'evaluation/trace.jsonl').read_bytes().splitlines(),[json.loads(l) for l in (p/'control/audit.jsonl').open()]
a,aa=read('C18');b,bb=read('C21');x,xx=read('C10b');y,yy=read('C17-old')
assert a[:10]==b[:10]
assert aa[-1]['cmd']==bb[-1]['cmd']
assert x==y
assert [v['cmd'] for v in xx]==[v['cmd'] for v in yy]
last=bb[-1];delta=[u-v for u,v in zip(last['cmd']['xyz'],last['end46']['eef'])]
print(json.dumps(dict(C10b_C17_old_full_trace_equal=True,C18_C21_initial_10_equal=True,final_command_equal=True,C18_status=aa[-1]['receipt']['status'],C21_status=last['receipt']['status'],C21_total_steps=len(b),C21_move_steps=[v['end']-v['start'] for v in bb[1:]],C21_residual_m=math.sqrt(sum(v*v for v in delta)),scope='fixed-command path witness, no grasp or autonomy proof'),indent=2))
