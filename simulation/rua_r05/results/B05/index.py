"""Content-address the actual local originals; no evidence regeneration."""
from pathlib import Path
import sys,json,hashlib
root=Path(__file__).resolve().parents[1]
runs=Path('runs')
def file(p):
    return {'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
index={}
for tag in ['R05B178-180','R05B181','R05B182','R05B183']:
    for p in sorted((runs/tag).glob('*.json')):
        index[str(p)]=file(p)
        if 'request' in p.name:
            assert index[str(p)]==file(root/'B02'/'request.json')
        else:assert index[str(p)]==file(root/'B02'/p.name)
for folder in ['B02','B04','B05']:
    for p in sorted((root/folder).iterdir()):
        if p.is_file() and p!=root/'B05'/'originals.json':
            index[str(p.relative_to(root))]=file(p)
for row in json.loads((root/'B04/index.json').read_bytes()).values():
    for k,(sha,n,inc) in row['files'].items():
        assert file(runs/k)==dict(bytes=n,sha256=sha),k
print(json.dumps(index,indent=2))
