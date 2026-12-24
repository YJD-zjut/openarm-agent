"""Read-only camera provenance and pixel change. No task labels or policy actions."""
import base64
import hashlib
import io
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pixels(b):
    with Image.open(io.BytesIO(b)) as im:
        return np.asarray(im.convert('RGB'))


def audit(root, manifest):
    hashes = {r.split('\t', 2)[2]:r.split('\t')[0] for r in manifest.read_text().splitlines()}

    def blob(k):
        b = (root/k).read_bytes()
        if sha(b) != hashes[k]:
            raise ValueError(k)
        return b

    def read(k):
        return json.loads(blob(k))

    turns = sorted(int(k.split('.')[0]) for k in hashes
                   if k.endswith('.request.json') and k.split('.')[0].isdigit())
    assert turns == list(range(len(turns)))
    bodies = {}
    for name in hashes:
        if name.endswith('.body.json'):
            b = read(name)['measurement']
            sid = b['state_id']
            assert name == sid+'.body.json'
            bodies[sid] = b
    images = defaultdict(list)
    first_id = {}
    for i in turns:
        req = read(f'{i}.request.json')
        resp = read(f'{i}.response.json')
        assert resp['delivery'] == 'reply_received'
        for msg in req['messages']:
            parts = msg['content']
            if not isinstance(parts, list):
                parts = [dict(type='text', text=parts)]
            for item in parts:
                if item['type'] == 'image_url':
                    raw = base64.b64decode(item['image_url']['url'].split(',',1)[1],validate=True)
                    img = pixels(raw)
                    images[(img.shape,sha(img.tobytes()))].append(i)
                elif item['type'] == 'text':
                    for sid in bodies:
                        if sid in (item['text'] or ''):
                            first_id.setdefault(sid,i)
    previous = {}
    rows = []
    by_image = defaultdict(list)
    for sid, body in sorted(bodies.items(), key=lambda pair:pair[1]['time_s']):
        pose = read(sid+'.json')
        for cam in ('d415','d435'):
            prefix = sid+cam
            rgb = pixels(blob(prefix+'.png'))
            z = np.load(io.BytesIO(blob(prefix+'.npy')), allow_pickle=False)
            assert rgb.shape[:2] == z.shape
            valid = np.isfinite(z) & (z>0)
            key = (rgb.shape,sha(rgb.tobytes()))
            by_image[key].append([sid,cam])
            row = dict(camera=cam, sample_s=body['time_s'], sid=sid,
                       op=body.get('operation_count'), first_text_reference=first_id.get(sid),
                       first_equal_pixels=min(images[key],default=None), rgb_sha=key[1],
                       depth_sha=hashes[prefix+'.npy'], geometry_sha=hashes[sid+'.json'],
                       geometry_keys=list(pose), positive_finite=int(valid.sum()), pixels=z.size)
            if cam in previous:
                old_id, old_rgb, old_z, old_valid = previous[cam]
                common = valid & old_valid
                row.update(previous=old_id,
                           rgb_changed=int(np.any(rgb != old_rgb,axis=2).sum()),
                           depth_changed_common=int(np.count_nonzero((old_z!=z)&common)),
                           valid_switched=int(np.count_nonzero(old_valid!=valid)),
                           common=int(common.sum()))
            previous[cam] = sid, rgb, z, valid
            rows.append(row)
    for row in rows:
        row['candidate_sources'] = next(v for k,v in by_image.items() if k[1]==row['rgb_sha'])
    return dict(run=root.name, frames=rows, distinct_input_rgb=sum(bool(v) for v in images.values()),
                unmatched=[k[1] for k,v in images.items() if v and k not in by_image],
                camera_model=read('camera_model.json'))


if __name__ == '__main__':
    out = Path(os.environ['R04_OUTPUT'])
    result = []
    for i, name in enumerate(sys.argv[1:],1):
        case = audit(Path(name),out/f'E0{i}.tsv')
        for row in case['frames']:
            print(i,row['camera'],round(row['sample_s'],3),row['first_text_reference'],
                  row['first_equal_pixels'],row.get('rgb_changed'),row.get('depth_changed_common'),
                  len(row['candidate_sources']))
        result.append(case)
    (out/'result.json').write_text(json.dumps(result,indent=2))
