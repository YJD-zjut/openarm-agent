import base64
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from unittest import TestCase

from jsonschema import validate
import numpy as np
from PIL import Image

from rua_r04.controls import controls
from rua_r04.history import frame
from rua_r04.transient import Process


class TestHistory(TestCase):
    def test_prior_controls(self):
        controls()

    def test_observation_only(self):
        e=Process(True)
        cfg,tools,prompt,budget=e.setup()
        self.assertEqual((cfg,tools,prompt,budget), Process(False).setup())
        schema={t['function']['name']:t['function']['parameters'] for t in tools}
        s=e.sim_class(cfg)
        print('observation only',s.run.name)
        ev=dict(calls=[],observations=[],search=[])
        def call(name,**a):
            validate(a,schema[name])
            r=e.call(s,name,a,ev)
            images=e.images_for(s,name,a,r)
            json.dumps(r,allow_nan=False)
            return r,images
        try:
            self.assertIsNone(s.snap)
            started,_=call('watch_camera',views=['d415'])
            self.assertIsNone(s.snap)
            self.assertEqual(started['initial']['latest'][0]['status'],'view_only')
            call('stop_watch',reference=started['reference'])
            call('get_robot_snapshot')
            sid=s.snap
            initial=s.d.qpos.copy()
            motion=dict(action='move_relative',assessment=dict(holding_state='empty',reason='static query'),frame='base',translation_m=[0.,0.,0.],
                        rotation_vector_rad=[0.,0.,0.],snapshot_id=sid)
            plan,_=call('check_motion',**motion)
            self.assertTrue(plan['snapshot_valid_for_dispatch'])
            self.assertEqual(plan['query_basis']['operation_count'],0)
            s.snap=None
            expired,_=call('check_motion',**motion)
            self.assertFalse(expired['snapshot_valid_for_dispatch'])
            self.assertEqual(expired['feasible'],plan['feasible'])
            self.assertEqual(expired['query_basis'],plan['query_basis'])
            self.assertRaisesRegex(ValueError,'stale_snapshot',s.dispatch,
                'execute_robot_action',action='move_relative',frame='base',
                translation_m=[0.,0.,0.],rotation_vector_rad=[0.,0.,0.],snapshot_id=sid,after_operation=0,
                assessment=dict(holding_state='empty',reason='stale reference negative'))
            self.assertFalse(s.ops)
            s.snap=sid
            q,images=call('watch_camera',snapshot_id=sid,views=['d435','d415'])
            self.assertFalse(images)
            ref=q['reference']
            self.assertEqual([x['status'] for x in q['initial']['latest']],['view_only']*2)
            sample,images=call('read_watch_images',reference=ref,revisions=[2,1],pixel=[10,12])
            self.assertFalse(sample['action_snapshot'])
            self.assertEqual([x['camera'] for x in sample['frames']],['d415','d435'])
            self.assertEqual(len(images),4)
            for item,im in zip(sample['frames'],images[1::2]):
                event,obs=frame(s,ref,item['revision'])
                raw=base64.b64decode(im['image_url']['url'].split(',')[1])
                self.assertTrue(np.array_equal(obs.rgb,np.asarray(Image.open(BytesIO(raw)))))
                self.assertEqual(obs.rgb[12,10].tolist(),item['rgb'])
                self.assertRaises(ValueError,s.current,item['state_id'])
                self.assertEqual(event['evidence'],item['evidence'])
            self.assertEqual(call('read_watch_images',reference=ref,revisions=[3])[1],[])
            self.assertEqual(call('read_watch_images',reference='wrong',revisions=[1])[1],[])
            self.assertTrue(call('watch_camera',snapshot_id='stale',views=['d435'])[0]['error'])
            call('stop_watch',reference=ref)
            self.assertIsNone(s.stream)
            self.assertEqual(len(call('read_watch_images',reference=ref,revisions=[1])[1]),2)
            original=s.subscriptions[ref]
            s.subscriptions[ref]=deepcopy(original)
            s.subscriptions[ref].log[0]['evidence']='invalid'
            self.assertEqual(call('read_watch_images',reference=ref,revisions=[1])[0]['error'],'archive_integrity')
            s.subscriptions[ref]=original
            self.assertTrue(np.array_equal(initial,s.d.qpos))
            self.assertEqual(s.snap,sid)
            self.assertFalse(s.ops)
        finally:
            s.close()
