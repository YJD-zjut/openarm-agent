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
          ('late7',): [('R06S007',95)],
          ('8',): [('R06S008',105),('R06D001',13)],
          ('d2',): [('R06D002',13)],
          ('9',): [('R06S009',45)],
          ('10',): [('R06S010',75),('R06D003',13)],
          ('d4',): [('R06D004',13)],
          ('d5',): [('R06D005',13)],
          ('11',): [('R06S011',75)],
          ('s12',): [('R06S012',183)],
          ('s13',): [('R06S013',130)]}
for tag,count in groups[tuple(sys.argv[1:])]:
    root = src/tag
    cue=(root/'r06-opinion/candidate-1.json').exists()
    if cue:
        meta = json.loads((root/'r06-opinion/candidate-1.json').read_bytes())['source']
        run = meta['run']
    elif tag.startswith('R06D') or tag in ('R06S009','R06S010','R06S011','R06S012','R06S013'):
        run = (root/'originals.sha256').read_text().splitlines()[0].split()[1].split('/')[0]
    else:
        run = json.loads((root/('exchanges.json' if tag=='R06S006' else 'windows.json')).read_bytes())['run']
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
