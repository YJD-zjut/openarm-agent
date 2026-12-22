"""Portable synthetic RGB-D fixture for Monitor's exact protocol tests.

Reuses unchanged original test methods, not their missing historical images.
Synthetic fixture results never substitute for original observation validation.
No simulation, model, HTTP connection or privileged physical labels.
"""
import base64,hashlib,io,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
from PIL import Image
from rua_r05m import semantic_view_test as original
from rua_r05m.semantic_view import SegmentService,WEIGHTS


class SyntheticSemantic(original.Semantic):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)/'synthetic-protocol-fixture';root.mkdir()
        self.sid='synthetic-capture';t=.45000000000000034;h,w=3,4
        Image.fromarray(np.full((h,w,3),128,dtype=np.uint8)).save(root/(self.sid+'d415.png'))
        np.save(root/(self.sid+'d415.npy'),np.ones((h,w)))
        frame=dict(camera_name='d415',sim_time=t,revision=self.sid+'d415',T_base_optical=np.eye(4).tolist(),
            components=dict(aligned=True,image=self.sid+'d415.png',depth_m=self.sid+'d415.npy',
                intrinsics=dict(width=w,height=h,fx=100.,fy=100.,ppx=2.,ppy=1.5)))
        (root/(self.sid+'.json')).write_text(json.dumps(dict(run_id=root.name,snapshot_id=self.sid,sim_time=t,frames=dict(d415=frame))))
        self.sim=SimpleNamespace(run=root,d=SimpleNamespace(time=t),frames={'d415':(None,np.zeros((h,w)),None)},current=Mock())
        self.service=SegmentService(0);self.requests=[];self.change=lambda r:r
        def call(method,path,value=None):
            if method=='POST':
                self.requests.append(value)
                self.identity=dict(request_id=value['client_request_id'],run_id=root.name,model_revision=WEIGHTS)
                return 202,dict(identity=self.identity)
            q=self.requests[-1];masks=np.zeros((0,h,w),dtype=bool);buf=io.BytesIO();np.savez_compressed(buf,masks=masks)
            r=dict(client_request_id=q['client_request_id'],source=q['source'],description=q['description'],image_sha256=q['image_sha256'],weights_sha256=WEIGHTS,
                instances=0,scores=[],boxes_xyxy=[],masks_npz_base64=base64.b64encode(buf.getvalue()).decode(),mask_array_sha256=hashlib.sha256(masks.tobytes()).hexdigest(),inference_s=.01)
            return 200,dict(identity=self.identity,response=self.change(r))
        self.service.call=call

    def test_fixture_explicitly_not_original_sensor_data(self):
        self.assertEqual(self.sim.run.name,'synthetic-protocol-fixture')
        self.assertEqual(self.sim.frames['d415'][1].shape,(3,4))
        self.assertEqual(self.requests,[])

    def test_capture_changed_during_service_wait_rejected_without_resubmit(self):
        self.sim.current.side_effect=[None,ValueError('stale snapshot')]
        with self.assertRaisesRegex(ValueError,'stale snapshot'):self.query()
        self.assertEqual(len(self.requests),1)

    def test_mask_shape_mismatch_is_not_valid_geometry(self):
        def wrong_shape(r):
            masks=np.zeros((0,4,3),dtype=bool);buf=io.BytesIO();np.savez_compressed(buf,masks=masks)
            return dict(r,masks_npz_base64=base64.b64encode(buf.getvalue()).decode(),mask_array_sha256=hashlib.sha256(masks.tobytes()).hexdigest())
        self.change=wrong_shape
        with self.assertRaisesRegex(ValueError,'mask identity'):self.query()
        self.assertEqual(len(self.requests),1)
