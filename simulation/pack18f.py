from pathlib import Path
import sys,hashlib,json,tarfile
R=Path('runs')
group=sys.argv[1]
from fixtures18f import directory
out=Path('../../v18f/release')
files=[]
def collect(p):
    for f in sorted(p.rglob('*')):
        if not f.is_file():continue
        assert not f.is_symlink() and f.suffix in ('.json','.jsonl','.npz','.npy','.png','.bddl')
        files.append(f)
collect(directory(group))
for name in ['Q18f','G18f','L18f','T18f']:
    slot=R/name/group
    if not slot.exists():
        if name=='T18f':continue
        trigger=R/'Q18f'/group/'trigger.json'
        assert name!='Q18f' and (not trigger.exists() or json.loads(trigger.read_text())['turn']==13)
        continue
    collect(slot)
    f=R/json.loads((slot/'run.json').read_text())['run']
    assert f.parent==R and len(f.name)==32 and (f/'events.json').exists()
    collect(f)
assert len(files)==len(set(files))
with (out/(group+'.sha256')).open('x') as manifest,tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as tar:
    for f in files:
        print(hashlib.sha256(f.read_bytes()).hexdigest(),str(f),sep='  ',file=manifest)
        tar.add(f)
