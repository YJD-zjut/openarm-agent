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
for g in ('A017c','A117c','P17c','matchedP17c','matchedA117c','late17c'):
    collect(R/g)
    for p in sorted((R/g).glob('*/run.json')):
        f=R/json.loads(p.read_text())['run']
        assert f.parent==R and len(f.name)==32
        collect(f)
files.append(R/'probe17c.jsonl')
collect(R/json.loads((R/'probe17c.jsonl').read_text())['run'])
collect(R/'45591f5d5a534ffc83951a94389b9c5b')
assert len(files)==len(set(files))
with (out/'raw.sha256').open('x') as manifest,tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as tar:
    for f in files:
        print(hashlib.sha256(f.read_bytes()).hexdigest(),str(f),sep='  ',file=manifest)
        tar.add(f)
