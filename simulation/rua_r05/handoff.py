"""Compact closed-episode originals using existing PNG dedup, with explicit omissions."""
import gzip
import hashlib
import json
from pathlib import Path
from r02_pack import pack,restore


def create(root,dest):
    root=Path(root);dest=Path(dest)
    ledger,=root.glob('?'*32+'.jsonl')
    last=json.loads(ledger.read_bytes().splitlines()[-1])
    if last['kind']!='end':raise ValueError('live episode')
    pack(root,dest)
    # Existing pack omits dense independent samples; preserve byte-restorable
    # compressed copies for physical review, rather than only a model summary.
    for key in ('evaluation/a11.jsonl','evaluation/pairs.jsonl','evaluation/boundary.jsonl'):
        f=root/key
        if f.exists():
            out=dest/(key+'.gz');out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(gzip.compress(f.read_bytes(),compresslevel=3,mtime=0))
    index=json.loads((dest/'files.json').read_bytes())
    matched=[];omitted=[]
    for name,expected in index.items():
        f=dest/name
        if name.endswith('.wire'):
            continue  # restore independently checks all deduplicated wires.
        if f.exists():raw=f.read_bytes()
        elif Path(str(f)+'.gz').exists():raw=gzip.decompress(Path(str(f)+'.gz').read_bytes())
        else:omitted.append(name);continue
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError(name)
        matched.append(name)
    restore(dest,None)
    note=dict(original_run=root.name,original_path=str(root.resolve()),
              included_nonwire=matched,omitted=omitted,full_backup=False,
              scope='Included wires and compressed files restored and hashed; omitted source files remain only at original path.')
    (dest/'coverage.json').write_text(json.dumps(note,indent=2))
    return note


if __name__=='__main__':
    import sys
    print(json.dumps(create(sys.argv[1],sys.argv[2]),indent=2))
