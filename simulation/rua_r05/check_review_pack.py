"""Check included original bytes without extracting or executing archive members.

Supports legacy root-level S001 packs and wrapper/run-UUID handoffs, including
compressed independent physical samples. Explicit omissions remain unavailable.
"""
import gzip
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path, PurePosixPath


def relative(name):
    p=PurePosixPath(name)
    if not name or p.is_absolute() or '..' in p.parts:
        raise ValueError('invalid archive path')
    return p


def check(path):
    matched=[];missing=[]
    with tarfile.open(path,'r:xz') as archive:
        blobs={}
        for member in archive:
            p=relative(member.name)
            if member.isdir():continue
            if not member.isfile():raise ValueError('non-regular archive member')
            key=p.as_posix()
            if key in blobs:raise ValueError('duplicate archive member')
            blobs[key]=archive.extractfile(member).read()
    indexes=sorted(p for p in blobs if PurePosixPath(p).name=='files.json')
    if not indexes:raise ValueError('missing original-file manifest')
    for manifest in indexes:
        base=PurePosixPath(manifest).parent
        pool=base.parent
        index=json.loads(blobs[manifest])
        if not isinstance(index,dict):raise ValueError('invalid original-file manifest')
        for name,expected in index.items():
            name=relative(name).as_posix()
            if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected):
                raise ValueError('invalid original digest')
            key=(base/name).as_posix()
            if name.endswith('.wire'):
                refs=blobs[key+'.refs']
                raw=re.sub(b'@R02PNG([0-9a-f]{64})@',
                    lambda m:blobs[(pool/(m[1].decode()+'.b64')).as_posix()],refs)
            elif key in blobs:raw=blobs[key]
            elif key+'.gz' in blobs:raw=gzip.decompress(blobs[key+'.gz'])
            else:missing.append(key);continue
            if hashlib.sha256(raw).hexdigest()!=expected:
                raise ValueError('hash mismatch '+key)
            matched.append(key)
    return dict(runs=[str(PurePosixPath(p).parent) for p in indexes],
                matched_files=len(matched),unavailable=missing,
                authority='Original-byte validation for included files only; not a full backup, physical score or independent scientific review.')


if __name__=='__main__':
    print(json.dumps(check(sys.argv[1]),indent=2))
