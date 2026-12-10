"""Camera routing with synthetic faults and sealed real RGB-D replay. No robot I/O."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"src"))
from copy import deepcopy
from unittest.mock import Mock
import pytest
from openarm_mcp.grasp_preview import GraspPreview
from openarm_mcp.errors import AdapterError
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.replay_reader import ReplayReader


def surface(camera,x=0.,area=.5,valid=True):
    geom={'status':'preview' if valid else 'rejected','target_id':'red_cube','base_frame':'base',
          'surface':{'top_center_base_m':[x,0.,0.3],'footprint_base_m':[[0,0,1]]*4} if valid else None,
          'depth_evidence':{'support_area_fraction':area}}
    return {'preview_id':camera,'candidate_generated':valid,'geometry_evidence':geom,
            'blockers':[] if valid else ['depth_missing'],'candidates':[{'candidate_id':camera+':0'}] if valid else [],
            'failure_type':None if valid else 'geometry_evidence_insufficient'}


def adapter(results):
    g=object.__new__(GraspPreview)
    g.store=Mock();g.store.get.return_value={'frames':{c:{'source':'robot_bridge','revision':c+':r'} for c in ('d415','d435')}}
    g.call=Mock(side_effect=lambda name,args:deepcopy(results[args['camera_name']]))
    g.previews={c:(deepcopy(r),[0]*7) for c,r in results.items()}
    return g


def request():return {'snapshot_id':'s','camera_name':'auto','object_id':'red_cube','strategy':'auto','bbox_1000':[1,2,3,4],
    'camera_regions':{'d415':{'bbox_1000':[10,20,30,40]},'d435':{'bbox_1000':[50,60,70,80]}}}


def test_uses_original_quality_selector_and_independent_regions():
    g=adapter({'d415':surface('d415',area=.8),'d435':surface('d435',x=.02,area=.4)})
    result=g.dual(request());e=result['dual_camera_evidence']
    assert e['selected_camera']=='d415' and not e['point_cloud_fusion_performed']
    assert e['comparison']['position_disagreements_m'][0]['norm_m']==pytest.approx(.02)
    assert e['comparison']['cross_camera_status']=='reported_not_bounded'
    assert [x.args[1]['bbox_1000'] for x in g.call.call_args_list]==[[10,20,30,40],[50,60,70,80]]
    assert not e['cross_camera_synchronized']


@pytest.mark.parametrize('bad',['d415','d435'])
def test_failure_of_one_camera_does_not_suppress_valid_other(bad):
    g=adapter({c:surface(c,valid=c!=bad) for c in ('d415','d435')})
    r=g.dual(request());assert r['candidate_generated']
    assert r['dual_camera_evidence']['selected_camera']!=bad
    assert r['dual_camera_evidence']['per_camera'][bad]['failure_type']=='geometry_evidence_insufficient'


def test_preference_cannot_force_invalid_camera_or_fabricate_target():
    g=adapter({'d415':surface('d415',valid=False),'d435':surface('d435')})
    a=request();a['preferred_camera']='d415';assert g.dual(a)['dual_camera_evidence']['selected_camera']=='d435'
    a['camera_regions'].pop('d415');r=g.dual(a)
    assert not r['dual_camera_evidence']['per_camera']['d415']['target_assessed']


def test_both_fail_no_generated_candidate():
    r=adapter({c:surface(c,valid=False) for c in ('d415','d435')}).dual(request())
    assert not r['candidate_generated'] and r['failure_type']=='no_camera_with_usable_geometry'


def test_auto_contract_needs_only_independent_camera_rois():
    from jsonschema import validate, ValidationError
    from openarm_mcp.grasp_preview import schema
    a=request();a.pop('bbox_1000')
    validate(a,schema('prepare_grasp_preview'))
    g=adapter({'d415':surface('d415'),'d435':surface('d435')})
    # Exercise production dispatch, not only dual(). Each per-camera call still
    # receives its own ROI and the existing geometry checks remain unchanged.
    assert GraspPreview._call(g,'prepare_grasp_preview',a)['candidate_generated']
    a['support_region_1000']=[1,2,3,4]
    with pytest.raises(ValidationError):validate(a,schema('prepare_grasp_preview'))


def test_single_camera_missing_roi_rejected_before_geometry():
    from jsonschema import validate, ValidationError
    from openarm_mcp.grasp_preview import schema
    a={'snapshot_id':'s','camera_name':'d415','object_id':'red_cube','strategy':'auto'}
    with pytest.raises(ValidationError):validate(a,schema('prepare_grasp_preview'))
    with pytest.raises(AdapterError,match='Single-camera preview requires bbox_1000'):
        GraspPreview._call(object.__new__(GraspPreview),'prepare_grasp_preview',a)


@pytest.mark.parametrize('change',[{'camera_regions':{}},{'support_reason':'shared invalid pixel patch'}, {'preferred_camera':'webcam'}])
def test_invalid_dual_arguments(change):
    g=adapter({c:surface(c) for c in ('d415','d435')});a=request();a.update(change)
    with pytest.raises(AdapterError):g.dual(a)


def test_sealed_real_rgbd_dual_analysis_retains_replay_provenance():
    store=SnapshotStore();snap,_=ReplayReader(store).call({'case_id':'target_identified'})
    g=GraspPreview(store);a=request();a['snapshot_id']=snap['snapshot_id'];a['bbox_1000']=[500,500,780,800]
    a['camera_regions']={'d415':{'bbox_1000':[500,500,780,800]},'d435':{'bbox_1000':[0,0,100,100]}}
    r=g.call('prepare_grasp_preview',a)
    assert r['candidate_generated'] and r['source']=='replay'
    assert r['dual_camera_evidence']['selected_camera']=='d415'
    assert not r['ready_for_execution'] and not r['execution_authorized']
    stored,_=g.previews[r['preview_id']]
    assert stored['dual_camera_evidence']['per_camera']['d435']['revision']==snap['frames']['d435']['revision']
