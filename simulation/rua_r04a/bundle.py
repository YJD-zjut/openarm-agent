"""Layered archive of terminated trials. All files indexed; heavy arrays kept externally."""
import hashlib,tarfile,os,sys
from pathlib import Path
out=Path(os.environ['R04_OUTPUT'])
base=Path(sys.argv[1])
included={}
def digest(f):
    with f.open('rb') as stream:
        h=hashlib.sha256()
        for chunk in iter(lambda:stream.read(1048576),b''):h.update(chunk)
        return h.hexdigest()
with (out/'index.tsv').open('x') as m,tarfile.open(out/'evidence.tar.xz','x:xz',preset=2) as tar:
    for tag in sys.argv[2:]:
        job=out.parent/('R04M-'+tag)
        assert (job/'exit').exists()
        if tag[:4] in ('RA13','RA34'):
            assert (out.parent/('R04M-RA'+('14' if tag.startswith('RA13') else '35')+tag[-1])/'exit').read_text().strip().endswith(' 0')
        d=base/(job/'log').read_text().split()[1]
        assert d.is_dir()
        for f in sorted(d.rglob('*')):
            if not f.is_file():continue
            name='runs/'+str(f.relative_to(base))
            h=digest(f)
            print(h,f.stat().st_size,name,sep='\t',file=m)
            if f.suffix in ('.json','.jsonl','.png','.csv') or f.name=='physics.npz':
                assert name not in included
                included[name]=h
                tar.add(f,arcname=name)
with tarfile.open(out/'evidence.tar.xz') as t:
    for f in t:
        assert hashlib.sha256(t.extractfile(f).read()).hexdigest()==included.pop(f.name)
    assert not included
    print('verified',len(t.getnames()),digest(out/'evidence.tar.xz'))
