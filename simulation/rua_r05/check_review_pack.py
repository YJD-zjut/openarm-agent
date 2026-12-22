"""Offline integrity check of the compact handoff, no extraction or execution."""
import hashlib,json,re,sys,tarfile
from pathlib import Path

def check(path):
    matched=[];missing=[]
    with tarfile.open(path,'r:xz') as archive:
        blobs={}
        for m in archive.getmembers():
            if not m.isfile() or m.name.startswith('/') or '..' in Path(m.name).parts:
                raise ValueError('non-regular or invalid archive member')
            if m.name in blobs:raise ValueError('duplicate archive member')
            blobs[m.name]=archive.extractfile(m).read()
    for tag in ('S001','S002','S003'):
        index=json.loads(blobs[tag+'/files.json'])
        for name,expected in index.items():
            key=tag+'/'+name
            if name.endswith('.wire'):
                refs=blobs[key+'.refs']
                raw=re.sub(b'@R02PNG([0-9a-f]{64})@',
                    lambda m:blobs[m[1].decode()+'.b64'],refs)
            elif key in blobs:
                raw=blobs[key]
            else:
                missing.append(key);continue
            if hashlib.sha256(raw).hexdigest()!=expected:
                raise ValueError('hash mismatch '+key)
            matched.append(key)
    return dict(matched_files=len(matched),unavailable=missing,
                authority='original-byte validation for included files only')

if __name__=='__main__':
    print(json.dumps(check(sys.argv[1]),indent=2))
