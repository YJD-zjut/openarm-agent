from pathlib import Path
import sys,hashlib,json,tarfile
R=Path('runs')
group=sys.argv[1]
out=Path('../../v18d/release')
files=[]
def collect(p):
    for f in sorted(p.rglob('*')):
        if not f.is_file():continue
        assert not f.is_symlink() and f.suffix in ('.json','.jsonl','.npz','.npy','.png','.bddl')
        files.append(f)
if group=='transfer18c':
    for i in range(3):collect(R/'cross14'/str(1800+i))
collect(R/group)
for p in sorted((R/group).glob('*/run.json')):
    f=R/json.loads(p.read_text())['run']
    assert f.parent==R and len(f.name)==32
    collect(f)
assert len(files)==len(set(files))
with (out/(group+'.sha256')).open('x') as manifest,tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as tar:
    for f in files:
        print(hashlib.sha256(f.read_bytes()).hexdigest(),str(f),sep='  ',file=manifest)
        tar.add(f)
