"""Read-only local stream consumer. No access to simulator state or control."""
import hashlib
import json
from pathlib import Path
import time

import numpy as np


class Reader:
    def __init__(self, run):
        self.run = Path(run)
        self.seen = set()
        self.last = {}

    def receive(self, event):
        received = time.monotonic_ns()
        if event['run'] != self.run.name or event['clock'] != 'local_monotonic':
            raise ValueError('source')
        key = event['reference'], event['revision']
        if key in self.seen:
            raise ValueError('duplicate')
        if not event['captured_ns'] <= event['sensor_ready_ns'] <= event['published_ns'] <= received:
            raise ValueError('clock')
        camera = event['camera']
        stream = event['reference'], camera
        if event['captured_ns'] <= self.last.get(stream, -1):
            raise ValueError('late')
        name = event['state_id'] + camera + '.npz'
        if event['file'] != name or Path(name).name != name:
            raise ValueError('file')
        packet = (self.run/'stream'/name).read_bytes()
        if 'sha256:'+hashlib.sha256(packet).hexdigest() != event['evidence']:
            raise ValueError('digest')
        import io
        with np.load(io.BytesIO(packet),allow_pickle=False) as data:
            body = json.loads(str(data['body']))
            if (body['state_id'] != event['state_id'] or body['time_s'] != event['time_s']
                    or int(data['capture_ns']) != event['captured_ns']):
                raise ValueError('sample')
            pixels = data['rgb']
            depth = data['z']
            if pixels.shape[:2] != depth.shape:
                raise ValueError('unaligned')
            valid = int(np.count_nonzero(np.isfinite(depth) & (depth>0)))
            pixel_digest = hashlib.sha256(pixels.tobytes()).hexdigest()
        self.seen.add(key)
        self.last[stream] = event['captured_ns']
        return dict(run=event['run'],reference=key[0],revision=key[1],
                    operation_count=body['operation_count'],state_id=body['state_id'],
                    camera=camera,sim_s=body['time_s'],capture_ns=event['captured_ns'],
                    published_ns=event['published_ns'],received_ns=received,
                    ready_ns=time.monotonic_ns(),file=name,evidence=event['evidence'],
                    rgb_sha256=pixel_digest,positive_finite=valid)
