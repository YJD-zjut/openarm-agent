"""Post-exit Panda path: reuse R07m independent raw per-substep checker."""
import sys,json
from pathlib import Path
from rua_r07m.panda import actual_physics

def physical(root):
    root=Path(root)
    last=json.loads(next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()[-1])
    assert last['kind']=='end' and not last['unknown']
    raw={k:(root/k).read_bytes() for k in ('actual.xml','evaluation/a11.jsonl')}
    ops,clock=[list(map(json.loads,(root/k).read_bytes().splitlines())) for k in ('control/audit.jsonl','clock.jsonl')]
    return actual_physics(raw,ops,clock)[0]

if __name__=='__main__':print(json.dumps(physical(sys.argv[1]),indent=2))
