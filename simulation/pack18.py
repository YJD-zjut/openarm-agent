"""Allowlist only experiment data. Separate inputs, supervision, trial indexes."""
from pathlib import Path
import sys,hashlib,json,tarfile
R=Path('runs')
out=Path(sys.argv[1])
files=[]
def collect(p):
    for f in sorted(p.rglob('*')):
        if not f.is_file():continue
        assert not f.is_symlink() and f.suffix in ('.json','.jsonl','.npz','.npy','.png')
        files.append(f)
for g in ('V18','M18'):
    collect(R/g)
    for p in sorted((R/g).glob('*/run.json')):
        f=R/json.loads(p.read_text())['run']
        assert f.parent==R and len(f.name)==32
        collect(f)
for r in map(json.loads,(R/'M18/pairs.jsonl').read_text().splitlines()):
    collect(R/r['run'])
    if r['key'] in ('D31','D23'):collect(R/r['source'])
files.append(R/"probe18.json")
collect(R/json.loads((R/"probe18.json").read_text())["run"])
assert len(files)==len(set(files))
with (out/'raw.sha256').open('x') as manifest,tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as tar:
    for f in files:
        print(hashlib.sha256(f.read_bytes()).hexdigest(),str(f),sep='  ',file=manifest)
        tar.add(f)
