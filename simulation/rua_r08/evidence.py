"""Portable, verified motion evidence. Large image archives remain local with full digests."""
from pathlib import Path
import hashlib,json,sys,tarfile
def pack(tag):
    job=Path('runs/r08-jobs')/tag
    p=Path(next(l.strip() for l in (job/'log').read_text().splitlines() if '/runs/' in l and len(Path(l.strip()).name)==32))
    log=next(p.glob('?'*32+'.jsonl'))
    assert json.loads(log.read_bytes().splitlines()[-1])['kind']=='end'
    o=Path('rua_r08/results')/tag
    o.mkdir(exist_ok=True)
    files=[log,p/'actual.xml',p/'control/audit.jsonl',p/'evaluation/a11.jsonl',p/'evaluation/trace.jsonl']
    if tag=='R08S005':
        files.extend(p/f'{i}.{ext}' for i in (32,33,37,38,67,450,638,639) for ext in ('wire','response') if i!=639 or ext=='wire')
    other=[*job.glob('*'),Path('runs/g-attempt-'+tag)]
    mem=Path('runs/r08-memory')/(tag[3:]+'.jsonl')
    if mem.exists():other.append(mem)
    files.extend(other)
    def name(f):return str(f.resolve().relative_to(p.parent))
    allfiles={name(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [*p.rglob('*'),*other] if f.is_file()}
    (o/'originals.sha256').write_text(''.join(f'{h}  {n}\n' for n,h in sorted(allfiles.items())))
    target=o/'motion.tar.xz'
    with tarfile.open(target,'x:xz',preset=3) as t:
        for f in files:t.add(f,arcname=name(f),recursive=False)
    with tarfile.open(target) as t:
        assert {m.name:hashlib.sha256(t.extractfile(m).read()).hexdigest() for m in t}=={name(f):allfiles[name(f)] for f in files}
    (o/'motion.sha256').write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  motion.tar.xz\n')
    print(tag,len(allfiles),len(files),target.stat().st_size,flush=True)
if __name__=='__main__':
    for tag in sys.argv[1:]:pack(tag)
