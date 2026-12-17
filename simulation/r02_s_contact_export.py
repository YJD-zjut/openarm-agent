"""Lossless J05 source supplement. No simulation, no model, no permission changes."""
from pathlib import Path
import gzip,hashlib,json
root=Path('r02_evidence/S02-source')
manifest={}
inv=json.loads(Path('r02_inventory.json').read_text())
for tag in ('J053302','J054102'):
 source=Path(inv[tag]['root']); dest=root/tag;dest.mkdir(parents=True,exist_ok=True)
 for key in inv[tag]['files']:
  if key not in ('evaluation/a11.jsonl','evaluation/pairs.jsonl','actual.xml') and not key.endswith('.npz'):continue
  data=(source/key).read_bytes();assert hashlib.sha256(data).hexdigest()==inv[tag]['files'][key][1]
  out=dest/(key.replace('/','__')+'.gz');out.write_bytes(gzip.compress(data,mtime=0))
  assert gzip.decompress(out.read_bytes())==data
  manifest[str(out.relative_to(root))]=dict(original=key,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),compressed_sha256=hashlib.sha256(out.read_bytes()).hexdigest())
(root/'manifest.json').write_text(json.dumps(manifest,indent=2))
print(len(manifest),sum(p.stat().st_size for p in root.rglob('*') if p.is_file()))
