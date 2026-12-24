"""Read-only, full episode RGB-D provenance. Never infer attention from pixels."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image


def digest(b):
    return hashlib.sha256(b).hexdigest()


def rgb(path):
    with Image.open(path) as im:
        return np.asarray(im.convert('RGB'))


def audit(root):
    def read(name):
        return json.loads((root/name).read_bytes())
    turns = {}
    images = {}
    for i, _ in enumerate(read('events.json')['requests']):
        packet = read(f'{i}.request.json')
        turns[i] = json.dumps(packet['messages'])
        for message in packet['messages']:
            if not isinstance(message['content'], list):
                continue
            for part in message['content']:
                if part.get('type') != 'image_url':
                    continue
                data = base64.b64decode(part['image_url']['url'].split(',',1)[1],validate=True)
                array = rgb(io.BytesIO(data))
                key = (array.shape,digest(array.tobytes()))
                images.setdefault(key,set()).add(i)
    with np.load(root/'physics.npz',allow_pickle=False) as physics:
        t,q = physics['time'],physics['qpos']
    rows = []
    for file in sorted(root.glob('*.body.json')):
        body = read(file.name)['measurement']
        sid = body['state_id']
        snap = read(sid+'.json')
        assert snap['run_id']==root.name and snap['snapshot_id']==sid
        assert snap['sim_time']==body['time_s']
        near = int(np.argmin(abs(t-snap['sim_time'])))
        joints = snap['joint_state']['position']
        row = dict(snapshot=sid,operation=snap['operation_number'],sim_s=snap['sim_time'],
                   nearest_logged_dt_s=float(t[near]-snap['sim_time']),
                   nearest_logged_max_joint_delta=float(np.max(abs(q[near,:len(joints)]-joints))),
                   mentioned_turns=[i for i,s in turns.items() if sid in s],frames={})
        for name,frame in snap['frames'].items():
            assert name==frame['camera_name'] and frame['sim_time']==snap['sim_time']
            comp = frame['components']
            k = comp['intrinsics']
            z = np.load(root/comp['depth_m'],allow_pickle=False)
            pixels = rgb(root/comp['image'])
            assert z.shape==pixels.shape[:2]==(k['height'],k['width'])
            transform = np.array(frame['T_base_optical'])
            assert np.allclose(transform[3],[0,0,0,1])
            r = transform[:3,:3]
            assert np.allclose(r.T@r,np.eye(3)) and np.isclose(np.linalg.det(r),1)
            sha = digest(pixels.tobytes())
            row['frames'][name] = dict(revision=frame['revision'],rgb_sha=sha,
                depth_file_sha=digest((root/comp['depth_m']).read_bytes()),
                positive_finite=int(np.count_nonzero(np.isfinite(z)&(z>0))),
                total=z.size,reported_invalid=comp['invalid_depth'],
                pixel_matching_turns=sorted(images.get((pixels.shape,sha),set())),
                calibration_ref=sid+'.json#/frames/'+name)
        rows.append(row)
    return dict(run=root.name,frames=sorted(rows,key=lambda r:r['sim_s']),
                scope='Full pixel equality in client input only. Equal images can have multiple sources. No proof of attention, depth delivery, actual optical accuracy or control causality.')


if __name__=='__main__':
    report=audit(Path(sys.argv[1]))
    Path(os.environ['R04_OUTPUT'],'frames.json').write_text(json.dumps(report,indent=2))
    for row in report['frames']:
        print(round(row['sim_s'],4),row['operation'],row['nearest_logged_dt_s'],row['nearest_logged_max_joint_delta'],
              {k:(v['positive_finite'],v['pixel_matching_turns'][:1]) for k,v in row['frames'].items()})
