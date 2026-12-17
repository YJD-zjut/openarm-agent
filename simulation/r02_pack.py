"""Copy original evidence; store only one copy of repeated PNG base64 spans."""
import re,sys,json,hashlib,shutil
from pathlib import Path

def pack(root,dest):
    dest.mkdir(parents=True,exist_ok=False)
    def replace(m):
        key=hashlib.sha256(m[0]).hexdigest()
        f=dest.parent/(key+'.b64')
        if not f.exists(): f.write_bytes(m[0])
        assert f.read_bytes()==m[0]
        return ('@R02PNG'+key+'@').encode()
    hashes={}
    for f in root.rglob('*'):
        if not f.is_file():continue
        key=str(f.relative_to(root))
        data=f.read_bytes()
        hashes[key]=hashlib.sha256(data).hexdigest()
        if f.suffix=='.wire':
            raw=re.sub(b'(?<=data:image/png;base64,)[A-Za-z0-9+/=]+',replace,data)
            (dest/(key+'.refs')).write_bytes(raw)
        elif f.suffix in ('.response','.jsonl','.json') and key not in ('evaluation/pairs.jsonl','evaluation/boundary.jsonl','evaluation/a11.jsonl'):
            (dest/key).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(f,dest/key)
    (dest/'files.json').write_text(json.dumps(hashes,indent=2))
    restore(dest,None)

def restore(src,out):
    for key,h in json.loads((src/'files.json').read_text()).items():
        if not key.endswith('.wire'):continue
        raw=re.sub(b'@R02PNG([0-9a-f]{64})@',lambda m:(src.parent/(m[1].decode()+'.b64')).read_bytes(),
                   (src/(key+'.refs')).read_bytes())
        if hashlib.sha256(raw).hexdigest()!=h: raise ValueError(key)
        if out:
            if not re.fullmatch(r'[0-9]+\.wire',key): raise ValueError(key)
            with (out/key).open('xb') as f: f.write(raw)
if __name__=='__main__':
    restore(Path(sys.argv[1]),Path(sys.argv[2]))
