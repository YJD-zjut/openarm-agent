import base64
import copy
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import numpy as np
from rua_r05m.semantic_view import SegmentService, SemanticView, WEIGHTS
from rua_r05m.guard_feedback import GuardFeedback


class Semantic(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        original=Path('/home/yjd/evorua-r05-monitor/simulation/runs/207df9a8a9de4dc7b9dff50306c9176c')
        self.sid='24d7e8f4766b4078976fc6178c337332'
        root=Path(self.temp.name)/original.name;root.mkdir()
        for name in [self.sid+'.json',self.sid+'d415.png',self.sid+'d415.npy']:
            shutil.copyfile(original/name,root/name)
        self.sim=SimpleNamespace(run=root,d=SimpleNamespace(time=.45000000000000034),
            frames={'d415':(None,np.zeros((480,640)),None)},current=Mock())
        self.service=SegmentService(0)
        self.requests=[]
        self.change=lambda r:r
        def call(method,path,value=None):
            if method=='POST':
                self.requests.append(value)
                self.identity=dict(request_id=value['client_request_id'],run_id=self.sim.run.name,model_revision=WEIGHTS)
                return 202,dict(identity=self.identity)
            q=self.requests[-1];masks=np.zeros((0,480,640),dtype=bool);stream=io.BytesIO();np.savez_compressed(stream,masks=masks)
            r=dict(client_request_id=q['client_request_id'],source=q['source'],description=q['description'],
                image_sha256=q['image_sha256'],weights_sha256=WEIGHTS,instances=0,scores=[],boxes_xyxy=[],
                masks_npz_base64=base64.b64encode(stream.getvalue()).decode(),
                mask_array_sha256=hashlib.sha256(masks.tobytes()).hexdigest(),inference_s=.01)
            return 200,dict(identity=self.identity,response=self.change(r))
        self.service.call=call

    def query(self):return self.service.segment(self.sim,self.sid,'d415','banana')

    def test_empty_result_is_unknown_identity_and_no_capture(self):
        result=self.query()
        self.assertEqual(result['instances'],[])
        self.assertIsNone(result['physical_identity'])
        self.assertFalse(result['grasp_authorized'])
        self.assertFalse(result['new_capture'])
        self.assertFalse(result['source']['historical'])
        self.assertEqual(self.sim.current.call_count,2)
        self.assertEqual(len(self.requests),1)

    def test_query_model_and_source_mismatch_rejected(self):
        for field in ['description','weights_sha256','image_sha256','client_request_id']:
            with self.subTest(field=field):
                self.change=lambda r,field=field:dict(r,**{field:'wrong'})
                with self.assertRaisesRegex(ValueError,'source mismatch'):self.query()

    def test_mask_digest_rejected(self):
        self.change=lambda r:dict(r,mask_array_sha256='0'*64)
        with self.assertRaisesRegex(ValueError,'mask identity mismatch'):self.query()

    def test_connection_failure_never_resubmits(self):
        original=self.service.call
        def call(method,path,value=None):
            if method=='POST':return original(method,path,value)
            raise ConnectionError('unknown transport')
        self.service.call=call
        with self.assertRaises(ConnectionError):self.query()
        self.assertEqual(len(self.requests),1)

    def test_accepted_wrong_run_rejected_before_poll(self):
        original=self.service.call
        def call(method,path,value=None):
            self.assertEqual(method,'POST')
            code,result=original(method,path,value)
            result['identity']['run_id']='other-run'
            return code,result
        self.service.call=call
        with self.assertRaisesRegex(ValueError,'not accepted'):self.query()
        self.assertEqual(len(self.requests),1)

    def test_old_tools_prompt_and_body_preserved(self):
        old=GuardFeedback('ordinary');new=SemanticView('ordinary',semantic_port=0)
        a=old.setup();b=new.setup()
        self.assertEqual((a[0],a[2:]),(b[0],b[2:]))
        self.assertEqual(a[1],b[1][:-1])
        self.assertEqual(b[1][-1]['function']['name'],'segment_view')
        self.assertIs(old.sim_class,new.sim_class)
        self.assertEqual(old.system,new.system)


if __name__=='__main__':unittest.main()
