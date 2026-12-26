"""Verify Scientist original archive members before independent offline reuse."""
import hashlib
import json
import os
import sys
from pathlib import Path
import tarfile

out = Path(os.environ['R04_OUTPUT'])
src = out.parents[1]/'R05M-sources'
def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):
            h.update(b)
    return h.hexdigest()

groups = {(): [('R06S001',276),('R06S002',115)],
          ('cue',): [('R06S003',133),('R06S004',47)],
          ('pair56',): [('R06S005',103),('R06S006',49)],
          ('late7',): [('R06S007',95)]}
for tag,count in groups[tuple(sys.argv[1:])]:
    root = src/tag
    cue=tag in ('R06S003','R06S004','R06S005','R06S007')
    meta = json.loads((root/'r06-opinion/candidate-1.json').read_bytes())['source'] if cue else json.loads((root/('exchanges.json' if tag=='R06S006' else 'windows.json')).read_bytes())
    run = meta['run']
    manifest = {}
    for line in (root/'originals.sha256').read_text().splitlines():
        h,name = line.split(None,1)
        assert name not in manifest
        manifest[name] = h
    archive = root/'subset.tar.xz'
    assert digest(archive)==(root/'subset.sha256').read_text().split()[0]
    dest = out/tag
    seen = set()
    with tarfile.open(archive,'r|xz') as tf:
        for m in tf:
            f = dest/m.name
            assert m.isfile() and m.name in manifest and m.name not in seen
            assert f.resolve().is_relative_to(dest.resolve())
            f.parent.mkdir(exist_ok=True,parents=True)
            with f.open('xb') as writer:
                import shutil
                shutil.copyfileobj(tf.extractfile(m),writer)
            assert digest(f)==manifest[m.name],m.name
            seen.add(m.name)
    assert len(seen)==count
    if cue:
        for extra in [root/('r05-frame-%s.npz'%meta['step']),*(root/'r06-opinion').iterdir()]:
            assert digest(extra)==manifest[run+'/'+str(extra.relative_to(root))]
    if tag=='R06S001':
        extra='r05-frame-645.npz'
        assert digest(root/extra)==manifest[run+'/'+extra]
    print(tag,run,len(seen),len(manifest),digest(archive),flush=True)
