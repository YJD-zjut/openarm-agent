"""Offline, no extraction needed. Verify supplied originals and parent wire equality."""
from pathlib import Path
import hashlib,json,tarfile

root=Path(__file__).resolve().parent
manifest=json.loads((root/'manifest.json').read_bytes())
saved={}
for tag,row in manifest.items():
    p=root/(tag+'.tar.xz')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=row['sha256']:raise ValueError(tag)
    hashes={}
    with tarfile.open(p) as t:
        for f in t:
            if not f.isfile() or f.name in hashes:raise ValueError(f.name)
            data=t.extractfile(f).read()
            hashes[f.name]=hashlib.sha256(data).hexdigest()
            if f.name.endswith(('.wire','.response')):saved[tag,Path(f.name).name]=data
    if hashes!=row['files']:raise ValueError('file mismatch '+tag)
    print(tag,len(hashes))
for tag,turn,case in [('R05S014',67,'R05D082'),('S004-parent',23,'R05D083')]:
    if saved[tag,f'{turn}.wire']!=saved['D080-085',case+'.wire']:raise ValueError(case)
    print(tag,case,'wire equal; response equal:',saved[tag,f'{turn}.response']==saved['D080-085',case+'.response'])
