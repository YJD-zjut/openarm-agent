"""Actual closed S026 archive through production SensorSession, zero dispatch."""
import base64, copy, hashlib, io, json, tempfile
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from rua_r05.sensors import SensorSession

root=Path('runs/e805fa5ccd6443718a91c32fd80df1d6')
s=object.__new__(SensorSession)
s.diagnostic=dict(receipt=dict(status='unknown'),physical_stop='not established')
s.unknown=s.readonly=True
s.snapshot=None
s.seen=set();s.source='autonomous'
s.arm=SimpleNamespace(run=root)  # no live worker or physical method
records=[]
s.event=lambda kind,**kw:records.append(dict(kind=kind,**kw))
old=copy.deepcopy(s.diagnostic)
r=s.actor('archive-index','sensor_history',{})
assert r['status']=='read' and r['steps']
step=r['steps'][-1]
r=s.actor('archive-pixels','sensor_history',dict(step=step))
assert r['status']=='read' and r['action_snapshot'] is False
path=root/f'r05-frame-{step}.npz'
assert r['source']['evidence']=='sha256:'+hashlib.sha256(path.read_bytes()).hexdigest()
with np.load(path,allow_pickle=False) as z:
    imageparts=[c for c in s.extra['content'] if c['type']=='image_url']
    assert len(imageparts)==2
    pixelchecks=[]
    for camera,item in zip(('agentview','robot0_eye_in_hand'),imageparts):
        raw=base64.b64decode(item['image_url']['url'].split(',')[1])
        got=np.asarray(Image.open(io.BytesIO(raw)))
        assert np.array_equal(got,z[camera])
        pixelchecks.append(dict(camera=camera,pixels_sha256=hashlib.sha256(got.tobytes()).hexdigest()))
assert s.unknown and s.readonly and s.snapshot is None and s.diagnostic==old
assert s.extra['content'][0]['text'].startswith('Historical only.')
# A same-run but incorrectly named packet must not turn into a new observation.
with tempfile.TemporaryDirectory() as td:
    alias=Path(td)/f'r05-frame-{step+1}.npz'
    alias.write_bytes(path.read_bytes())
    s.arm=SimpleNamespace(run=Path(td))
    refused=s.actor('mismatched-step','sensor_history',dict(step=step+1))
    assert refused['status']=='not_started' and not refused['dispatched']
assert s.unknown and s.readonly and s.snapshot is None and s.diagnostic==old
print(json.dumps(dict(source_run=root.name,source_step=step,source=r['source'],
    pixels=pixelchecks,refused_mismatched_step=refused,
    isolation_preserved=True,model_generations=0,physical_steps=0,
    scope='Existing completed sensor packet only. Not terminal frame, new capture, execution reconciliation, permission or autonomous use.'),indent=2))
