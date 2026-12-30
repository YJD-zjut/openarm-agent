"""Monitor C: link the exact model image to its stream revision and subsequent qpos."""
import sys,json,tarfile,io,hashlib,base64
from pathlib import Path
from PIL import Image
import numpy as np
def sha(b):return hashlib.sha256(b).hexdigest()
def check(d):
    for row in (d/'SHA256SUMS').read_text().splitlines():
        h,f=row.split(maxsplit=1)
        assert sha((d/f).read_bytes())==h
    case=json.loads((d/'intervention.json').read_text())
    decisions=list(map(json.loads,(d/'decisions.jsonl').read_text().splitlines()))
    read,=[x for x in decisions if x['tool']=='read_motion_index']
    with tarfile.open(d/'core.tar.xz') as t:
        def raw(n):return t.extractfile(n).read()
        def obj(n):return json.loads(raw(n))
        w,=[obj(n) for n in t.getnames() if n.endswith('.wire.json')]
        stream=list(map(json.loads,raw('run/stream.jsonl').splitlines()))
        packet,=[x for x in stream if x['snapshot_id']==w['source']['snapshot_id']]
        b=raw('run/stream/'+packet['file'])
        assert 'sha256:'+sha(b)==packet['evidence']
        with np.load(io.BytesIO(b)) as z:
            rgb=z['rgb']
        png=base64.b64decode(w['image_base64'])
        assert sha(png)==w['image_sha256']
        np.testing.assert_array_equal(rgb,np.array(Image.open(io.BytesIO(png))))
        ops=obj('run/operations.json')
        offset=obj('run/layout.json')['block0']
        with np.load(io.BytesIO(raw('run/physics.npz'))) as z:
            pos=z['qpos'][:-120,offset:offset+3]
            j=obj('run/layout.json')['block1']
            desired=z['qpos'][np.argmin(abs(z['time']-stream[0]['time_s'])),j:j+2]-[0,.12]
        placed=[x for x in decisions if x['tool']=='place_on_support']
        assert len(placed)==sum(x['tool']=='place_on_support' for x in ops)
        error=None
        if placed:
            a=placed[0]
            assert read['ns']<a['ns']
            error=round(1000*np.linalg.norm(pos[-1,:2]-[a['args'][k] for k in ('x_m','y_m')]),3)
        print(d.name,case['layout'],case['case'],read['mode'],packet['revision'],round(packet['time_s'],3),len(placed),error,round(1000*np.linalg.norm(pos[-1,:2]-desired),3) if placed else None,round(1000*(pos[-1,2]-pos[0,2]),2))
for i in ('1R',*range(2,10)):check(Path(sys.argv[1])/f'M05-R07CL{i}')
