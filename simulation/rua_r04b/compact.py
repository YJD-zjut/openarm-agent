"""Lossless de-duplication only; check the original SHA256 on every reconstructed byte string."""
import re,os,hashlib,tarfile,io,sys
from pathlib import Path
sha=lambda b:hashlib.sha256(b).hexdigest()
pat= re.compile(rb'data:image/png;base64,[a-zA-Z0-9+/=]+')
ref= re.compile(rb'@RBPNG([a-f0-9]{64})@')
def check(path,index):
    expected={s.split('\t')[2]:s.split('\t')[0] for s in index.read_text().splitlines()}
    count=0
    with tarfile.open(path,'r|xz') as t:
        cache={}
        for f in t:
            b=t.extractfile(f).read()
            if f.name.startswith('images/'):
                assert f.name=='images/'+sha(b)
                cache[sha(b).encode()]=b
            else:
                raw=ref.sub(lambda m:cache[m[1]],b)
                assert sha(raw)==expected.pop(f.name)
                count+=1
    assert all(n.endswith(('.npy','.gz')) or ('/stream/' in n and n.endswith('.npz')) for n in expected),list(expected)[:4]
    print('reconstructed originals',count,'unique reused image literals',len(cache),'external only',len(expected))
def pack():
    out=Path(os.environ['R04_OUTPUT'])
    root=out.parent/'R04M-RB88'
    data={}
    def replace(m):
        key=sha(m[0])
        if key not in data:
            add('images/'+key,m[0])
            data[key]=True
        return b'@RBPNG'+key.encode()+b'@'
    def add(name,b):
        f=tarfile.TarInfo(name)
        f.size=len(b)
        dest.addfile(f,io.BytesIO(b))
    path=out/'compact.tar.xz'
    with tarfile.open(path,'x:xz',preset=4) as dest,tarfile.open(root/'evidence.tar.xz','r|xz') as t:
        for f in t:
            b=t.extractfile(f).read()
            assert not ref.search(b)
            add(f.name,pat.sub(replace,b) if f.name.endswith('.json') else b)
    check(path,root/'index.tsv')
if __name__=='__main__':
    if len(sys.argv)==3:check(*map(Path,sys.argv[1:]))
    else:pack()
