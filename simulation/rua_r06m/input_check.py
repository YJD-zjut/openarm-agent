"""Exercise image handoff on the full PAIR1 stream without a model request."""
import base64
from collections import defaultdict
import hashlib
import io
import json
import os
from pathlib import Path
from PIL import Image
from rua_r06m.visual_input import visual_input

out=Path(os.environ['R04_OUTPUT'])
result={}
for mode in ('serial','parallel'):
    run=json.loads((out.parent/'M01-R06PAIR1'/(mode+'.json')).read_bytes())
    root=Path('runs')/run['run']
    groups=defaultdict(list)
    for r in run['rows']:
        groups[r['state_id']].append(r)
    samples=[]
    for sid,rows in groups.items():
        msg=visual_input(root,rows)
        assert {r['camera'] for r in rows}=={'d415','d435'}
        for i,r in enumerate(rows):
            data=base64.b64decode(msg['content'][2*i+1]['image_url']['url'].split(',')[1],validate=True)
            with Image.open(io.BytesIO(data)) as im:
                assert hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()==r['rgb_sha256']
        samples.append(dict(sid=sid,views=len(rows),input_bytes=len(json.dumps(msg).encode())))
    a,b,c=run['rows'][:3]
    failures=[]
    for bad in ([a,b,b],[a,c],[dict(a,operation_count=999)],[dict(a,evidence='wrong')],[dict(a,run='wrong')]):
        try:visual_input(root,bad)
        except ValueError as exc:failures.append(str(exc))
        else:raise AssertionError('accepted invalid visual input')
    result[mode]=dict(run=run['run'],frames=samples,negative=failures)
    print(mode,len(samples),failures)
(out/'inputs.json').write_text(json.dumps(result,indent=2))
