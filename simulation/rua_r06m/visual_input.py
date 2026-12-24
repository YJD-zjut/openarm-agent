"""Convert an identified OpenArm read receipt to lossless multimodal input."""
import base64
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image


def visual_input(root, rows):
    root = Path(root)
    if not rows:
        raise ValueError('empty observation')
    first = rows[0]
    content = []
    cameras = set()
    for row in rows:
        if row['run'] != root.name or any(row[k] != first[k] for k in
                ('state_id','sim_s','operation_count','reference')):
            raise ValueError('mixed acquisition')
        camera = row['camera']
        if camera in cameras:
            raise ValueError('duplicate view')
        cameras.add(camera)
        name = row['state_id'] + camera + '.npz'
        if Path(name).name != name or name != row['file']:
            raise ValueError('source')
        packet = (root/'stream'/name).read_bytes()
        if row['evidence'] != 'sha256:'+hashlib.sha256(packet).hexdigest():
            raise ValueError('packet changed')
        with np.load(io.BytesIO(packet), allow_pickle=False) as d:
            b = json.loads(str(d['body']))
            if (b['state_id'],b['operation_count'],b['time_s'],int(d['capture_ns'])) != (
                    row['state_id'],row['operation_count'],row['sim_s'],row['capture_ns']):
                raise ValueError('sample changed')
            rgb = d['rgb']
            if hashlib.sha256(rgb.tobytes()).hexdigest() != row['rgb_sha256']:
                raise ValueError('rgb changed')
            png = io.BytesIO()
            Image.fromarray(rgb).save(png,format='PNG')
        meta = {k:row[k] for k in ('camera','state_id','operation_count','sim_s')}
        content.append(dict(type='text',text=json.dumps(meta)))
        content.append(dict(type='image_url',image_url=dict(url='data:image/png;base64,'+
                       base64.b64encode(png.getvalue()).decode('ascii'))))
    return dict(role='user',content=content)
