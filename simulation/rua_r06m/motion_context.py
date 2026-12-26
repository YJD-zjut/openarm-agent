"""Optional concurrent Self/World estimates from published frames only."""
from copy import deepcopy
import json
from threading import Lock
from time import monotonic_ns

import numpy as np
from scipy.spatial.transform import Rotation

from .motion_read import Consumer


class MotionContext:
    def __init__(self, reader):
        from .semantic_watch import _CameraFeed
        self.lock=Lock()
        self.rows=[]
        self.path=reader.run/(reader.key+'.context.jsonl')
        # Independent publication cursor: the inference reader can be busy.
        self.feed=_CameraFeed(reader.run,reader.reference,reader.feed.subscribed,
                              reader.camera,lambda *args,**kw:None)
        self.consumer=Consumer(reader,self.accept)

    def accept(self,packet):
        self.feed.poll()
        rev=self.feed.log.last
        event,obs=self.feed._verified(rev)
        src=packet['source']
        if (rev<src['archive']['revision'] or obs.identity.time_s<src['capture_sim_s']
                or event['camera']!=src['archive']['camera']):
            raise ValueError('inconsistent publication order')
        tcp=np.array(obs.body['tcp_m'])
        rotation=Rotation.from_quat(obs.body['quat_xyzw'])
        items=[]
        for r in packet['regions']:
            a=r['capture_relative']
            row=dict(region_id=r['region_id'],static_base_m=None,rigid_hand_base_m=None)
            if a is not None:
                row.update(static_base_m=a['visible_median_base_m'],
                           rigid_hand_base_m=(tcp+rotation.apply(a['offset_from_capture_tcp_local_m'])).tolist())
            items.append(row)
        record=dict(source=src['archive'],query_id=src['query_id'],cursor=packet['cursor'],
                    capture_state=src['state_id'],basis_revision=rev,basis_state=event['state_id'],
                    newer_frame=rev>src['archive']['revision'],delta_sim_s=obs.identity.time_s-src['capture_sim_s'],
                    sampled_contacts=obs.body['finger_contacts'],estimates=items,
                    as_of_ns=monotonic_ns(),current_pose=None,held=None)
        with self.path.open('a') as f:
            print(json.dumps(record,allow_nan=False),file=f)
        with self.lock:self.rows.append(record)

    def read(self,after):
        with self.lock:
            if type(after)!=int or not 0<=after<=len(self.rows):
                raise ValueError('invalid motion cursor')
            batch=self.rows[after:]
            cursor=len(self.rows)
        return dict(cursor=cursor,rows=deepcopy(batch),active=self.consumer.thread.is_alive(),
                    error=deepcopy(self.consumer.error),action_authorization=None,
                    meaning='Two hypotheses for each visible patch at basis_revision, not a new segmentation, object identity, current pose or proof of load. Newer frames may exist. Read images by reference and revision.')
