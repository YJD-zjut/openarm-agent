"""Opt-in current native RGB-D semantic query; old action tools remain unchanged."""
import base64
import hashlib
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import time
import uuid
import numpy as np
from agent import spec
from rua_r05m.guard_feedback import GuardFeedback
from rua_r05m.sam3_geometry import measure
from rua_r05m.sam3_worker import WEIGHTS


class SegmentService:
    def __init__(self,port):self.port=port
    def call(self,method,path,value=None):
        connection=HTTPConnection('127.0.0.1',self.port,timeout=10)
        try:
            connection.request(method,path,None if value is None else json.dumps(value).encode(),
                               {'Content-Type':'application/json'})
            result=connection.getresponse()
            return result.status,json.loads(result.read())
        finally:connection.close()

    def segment(self,sim,snapshot_id,camera,description):
        sim.current(snapshot_id)
        if camera not in ('d415','d435'):raise ValueError('unknown camera')
        if not isinstance(description,str) or not description.strip():raise ValueError('nonempty description required')
        source=dict(run_id=sim.run.name,snapshot_id=snapshot_id,camera=camera,sim_s=float(sim.d.time))
        raw=(sim.run/(snapshot_id+camera+'.png')).read_bytes()
        h,w=sim.frames[camera][1].shape
        rid='sam_'+uuid.uuid4().hex
        payload=dict(client_request_id=rid,run_id=sim.run.name,messages=[],tools=[],
            description=description,source=source,image_size=[w,h],
            image_sha256=hashlib.sha256(raw).hexdigest(),image_base64=base64.b64encode(raw).decode())
        record=sim.run/('semantic-'+rid)
        record.with_suffix('.request.json').write_text(json.dumps(payload))
        # Submit once. A disconnected/unknown query never causes resubmission.
        status,accepted=self.call('POST','/submit',payload)
        if (status!=202 or accepted['identity']['request_id']!=rid or
                accepted['identity']['run_id']!=sim.run.name or
                accepted['identity']['model_revision']!=WEIGHTS):raise ValueError('semantic request not accepted')
        record.with_suffix('.accepted.json').write_text(json.dumps(accepted))
        identity=accepted['identity']
        while True:
            status,state=self.call('GET','/requests/'+rid)
            if status!=200 or state['identity']!=identity:raise ValueError('semantic request identity mismatch')
            if any(k in state for k in ('failure','cancelled')):raise ValueError('semantic inference unresolved')
            if 'response'in state:break
            time.sleep(.2)
        response=state['response']
        record.with_suffix('.response.json').write_text(json.dumps(response))
        if response.get('error'):raise ValueError('semantic backend error: '+response['error'])
        if (response['client_request_id']!=rid or response['source']!=source or
                response['description']!=description or response['weights_sha256']!=WEIGHTS or
                response['image_sha256']!=payload['image_sha256']):raise ValueError('semantic result source mismatch')
        sim.current(snapshot_id)
        masks=np.load(io.BytesIO(base64.b64decode(response['masks_npz_base64'],validate=True)),allow_pickle=False)['masks']
        if (masks.dtype!=bool or masks.shape!=(response['instances'],h,w)or
                hashlib.sha256(masks.tobytes()).hexdigest()!=response['mask_array_sha256']):
            raise ValueError('semantic mask identity mismatch')
        record.with_suffix('.npz').write_bytes(base64.b64decode(response['masks_npz_base64'],validate=True))
        prediction=dict(response,query=description,request_id=rid)
        record.with_suffix('.json').write_text(json.dumps(prediction))
        result=measure(sim.run,record.with_suffix('.json'),record.with_suffix('.npz'))
        # The shared decoder labels archived files historical. Here the native
        # state was checked again after inference, so state the narrower live
        # recency claim explicitly; the capture remains simulated, not hardware.
        return dict(result,source=dict(result['source'],historical=False,
                    recency='Same current native state verified after inference; stored capture, not a new camera exposure.'),
            backend='SAM3-71ca477',inference_s=response['inference_s'],
            query_snapshot_current_at_return=True,new_capture=False,executed=False,
            note='Reading does not advance native simulation time. No automatic target association, grasp center or action permission.')


class SemanticView(GuardFeedback):
    def __init__(self,*args,semantic_port,**kwargs):
        super().__init__(*args,**kwargs)
        self.semantic=SegmentService(semantic_port)
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        tools.append(spec('segment_view','可选只读SAM3语义分割：自行指定描述、当前快照和相机，返回所有候选的可见RGB-D几何及来源。不是完整尺寸、物体身份、抓点或许可；不自动拍照、不推进物理时间。',
            dict(snapshot_id=dict(type='string'),camera=dict(type='string',enum=['d415','d435']),
                 description=dict(type='string',minLength=1)),['snapshot_id','camera','description']))
        return cfg,tools,prompt,budget
    def call(self,sim,name,args,events):
        if name!='segment_view':return super().call(sim,name,args,events)
        return self.semantic.segment(sim,**args)
