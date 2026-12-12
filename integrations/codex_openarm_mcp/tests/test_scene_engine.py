import numpy as np
import cv2
import pytest
from types import SimpleNamespace
from jsonschema import validate, ValidationError
from openarm_mcp.scene_engine import SceneEngine,schema


def fixture():
    image=np.zeros((100,100,3),np.uint8)
    image[30:60,35:60]=[0,140,255]
    z=np.full((100,100),.5,'<f4')
    z[30:60,35:60]=.45
    z[10,10]=0
    meta=dict(intrinsics=dict(width=100,height=100,ppx=50,ppy=50,fx=100,fy=100,coeffs=[0]*5),
              depth_from_color=dict(z_row=[0,0,1],z_translation_m=.01),
              color_timestamp_domain='test',depth_timestamp_domain='test',color_timestamp_ms=3,depth_timestamp_ms=4)
    frame=dict(camera_name='d415',source='synthetic',revision='a',valid=True,
        depth_bytes=z.tobytes(),image_bytes=cv2.imencode('.png',image)[1].tobytes(),
        components=dict(rgbd_metadata=meta,image={}))
    store=SimpleNamespace(get=lambda sid:dict(frames={frame['camera_name']:frame}))
    calib=SimpleNamespace(working_calibration=lambda f:({'working_configuration':{'version':'test'}},None),
                          base_camera=np.eye(4))
    return SceneEngine(store,calib),frame


def test_geometry():
    engine,f=fixture()
    v=engine.view('x','d415')
    assert np.allclose(v.pixel([50,50]),[0,0,.44])
    with pytest.raises(ValueError):v.pixel([10,10])
    assert not v.support()[0]['clearance_verified']
    f['camera_name']='d435'
    assert engine.view('x','d435').source['frame']=='d435_optical'
    f['components']['rgbd_metadata']['depth_timestamp_ms']=50
    with pytest.raises(ValueError):engine.view('x','d435')


def test_memory_and_shadow():
    engine,f=fixture()
    args=dict(snapshot_id='a'*32,camera='d415',description='orange shape',roi=[23,21,68,68])
    validate(dict(operation='segment',**args),schema())
    uid=engine.call('segment',**args)['measurements'][0]['measurement_id']
    assert engine.call('object',measurement_id=uid,include_mask=True)['mask_png']
    a=engine.call('collision',measurement_id=uid)
    assert not a['applied'] and not a['planning_authority']
    f['revision']='b'
    with pytest.raises(ValueError):engine.call('collision',measurement_id=uid)
    b=engine.call('segment',**args,same_object_as=uid)['measurements'][0]
    assert b['object_id']==uid and not b['comparison']['fused']
    assert len(engine.call('scene')['history'])==2
    with pytest.raises(ValidationError):validate(dict(operation='collision',measurement_id=uid,apply=True),schema())


def test_capture_mutation_and_identity():
    engine,f=fixture()
    args=dict(snapshot_id='a'*32,camera='d415',description='orange shape',roi=[23,21,68,68])
    uid=engine.call('segment',**args)['measurements'][0]['measurement_id']
    with pytest.raises(ValueError,match='self_link'):
        engine.call('segment',**args,same_object_as=uid)
    args['roi'][0]=20
    assert engine.call('object',measurement_id=uid)['roi_xyxy'][0]==23
    f['depth_bytes']=np.full((100,100),.4,'<f4').tobytes()
    with pytest.raises(ValueError,match='source_changed'):
        engine.call('collision',measurement_id=uid)


def test_fragment_limit():
    from openarm_mcp.segment import segment
    from unittest.mock import patch
    engine,_=fixture()
    def fragments(image,labels,*args):
        for i in range(10):
            for j in range(10):
                labels[i*10:i*10+5,j*10:j*10+5]=1
    with patch('cv2.grabCut',fragments):
        info,masks=segment(engine.view('x','d415'),'fragmented',[0,0,95,95])
    assert info['instances']==100 and len(masks)==32


def test_rejected_mask_points_remain_in_shadow():
    from openarm_mcp.scene_engine import shadow
    engine,_=fixture()
    v=engine.view('x','d415')
    mask=np.zeros(v.valid.shape,bool)
    mask[30:60,35:60]=True
    mask[50,50]=True
    v.depth[50,50]=.65
    v.xyz[50,50]=[0,0,.65]
    assert shadow(v,mask,'one')['residual_count']>=1


def test_metric_grasp_preview_requires_paired_tcp():
    engine,f=fixture()
    engine.calibration.base_camera=np.diag([1.,-1.,-1.,1.])
    args=dict(snapshot_id='a'*32,camera='d415',description='orange shape',roi=[23,21,68,68])
    def preview():
        uid=engine.call('segment',**args)['measurements'][0]['measurement_id']
        req=dict(operation='grasp_geometry',measurement_id=uid)
        validate(req,schema())
        with pytest.raises(ValidationError):
            validate(dict(req,object_dimensions_m=[.05]*3),schema())
        return engine.call(**req)
    out=preview()
    assert out['status']=='geometry_only' and not out['candidates'],out
    f['pairing']='legacy_rgbd_joint_timestamp_checked'
    f['components']['joint_state']=dict(name=['test'],position=[0])
    engine.calibration.model=SimpleNamespace(joint_names=['test'],forward=lambda _:np.eye(4))
    out=preview()
    assert out['status']=='preview' and len(out['candidates'])==4
    dims=out['box_hypothesis']['primitives'][0]['dimensions']
    assert dims[0]>dims[1]>.09 and dims[2]==pytest.approx(.05,abs=.001)
    assert all(not c['execution_authorized'] and c['opening_check']=='unknown'
               for c in out['candidates'])
    assert not out['planning_authority']
    uid=out['measurement_id']
    first=engine.call('collision',measurement_id=uid)
    second=engine.call('collision',measurement_id=uid,extend_to_support=True)
    assert second['version']!=first['version'] and not second['applied']
    assert np.all(np.array(second['box_dimensions_m'])>=first['box_dimensions_m'])
    assert second['box_dimensions_m'][2]>.049
    f['depth_bytes']=np.full((100,100),.5,'<f4').tobytes()
    out=preview()
    assert out['status']=='insufficient_evidence' and not out['candidates']


def test_batch_schema_and_order(monkeypatch):
    from openarm_mcp.scene_engine import model_schema
    assert 'oneOf' not in model_schema()
    args=dict(operation='segment_many',snapshot_id='a'*32,camera='d415',descriptions=['box','pen'])
    validate(args,schema())
    for bad in (dict(descriptions=['box']*2),dict(descriptions=['a','b','c','d','e']),
                dict(roi=[0,0,3,3]),dict(apply=True)):
        with pytest.raises(ValidationError):
            validate({**args,**bad},schema())
    engine,_=fixture()
    def batch(view,queries):
        return [(np.ones((100,100)),{}),(np.zeros((100,100)),{})]
    monkeypatch.setattr('openarm_mcp.scene_engine.predict',batch)
    a,b=engine.call(**args)['groups']
    assert a['measurements'][0]['description']=='box'
    assert not b['measurements'] and not b['absence_proven']
