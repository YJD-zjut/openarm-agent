"""Index original source runs; no deletion or migration."""
import json,hashlib
from pathlib import Path

def collect():
 out={}
 for f in sorted(Path('/tmp/r02s').glob('S*.log')):
  lines=f.read_text().splitlines()
  if not lines or not lines[0].startswith('/'):continue
  p=Path(lines[0])
  if not p.is_dir():continue
  t=p/'evaluation/trace.jsonl';responses=list(p.glob('*.response'));wires=list(p.glob('*.wire'))
  files={str(q.relative_to(p)):dict(bytes=q.stat().st_size,sha256=hashlib.sha256(q.read_bytes()).hexdigest()) for q in sorted(p.rglob('*')) if q.is_file()}
  out[f.stem]=dict(root=str(p),files=files,steps=len(t.read_text().splitlines()) if t.exists() else 0,requests=len(wires),responses=len(responses),known_tokens=sum(json.loads(q.read_bytes())['usage']['total_tokens'] for q in responses))
 return dict(owner='Scientist',date='2026-12-17',storage='desktop /dev/nvme0n1p5',full_remote_backup_verified=False,runs=out,totals={k:sum(x[k] for x in out.values()) for k in ('steps','requests','responses','known_tokens')})
if __name__=='__main__':
 obj=collect();Path('r02_s_inventory.json').write_text(json.dumps(obj,indent=1));print(obj['totals'])
