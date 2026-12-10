"""Synthetic depth faults + sealed geometry; NOT live robot success tests."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pytest

from openarm_mcp.decision_evidence import DecisionEvidence
from openarm_mcp.grasp_preview import GraspPreview
from openarm_mcp.snapshot_store import SnapshotStore,public_snapshot
from openarm_mcp.errors import AdapterError


@pytest.fixture(scope='module')
def evidence():return DecisionEvidence(GraspPreview(SnapshotStore()))


def frame(camera='d415'):
    image=np.zeros((20,24,3),np.uint8);image[3:17,4:20]=[0,0,255]
    ok,jpeg=cv2.imencode('.jpg',image);assert ok
    intr={'width':24,'height':20,'fx':100.,'fy':100.,'ppx':12.,'ppy':10.,'coeffs':[0.]*5,'model':'none'}
    meta={'intrinsics':intr,'depth_from_color':{'z_row':[0.,0.,1.],'z_translation_m':.01}}
    q=[0.]*7
    return {'camera_name':camera,'source':'robot_bridge','revision':camera+':r',
        'pairing':'test_exact_pair','freshness':'unknown','image_bytes':jpeg.tobytes(),
        'depth_bytes':np.full((20,24),.5,dtype='<f4').tobytes(),
        'components':{'image':{'received_unix_ns':200,'camera_serial':'035622061159' if camera=='d415' else '216322071123'},
          'joint_state':{'name':[f'openarm_right_joint{i}' for i in range(1,8)],'position':q,'stamp_ns':190},'rgbd_metadata':meta},
        'calibration_reference':{'camera_serial_matches':True,'extrinsics_independently_verified':False}}


def test_both_camera_depth_analyzed_without_full_cube_fit(evidence):
    frames={'d415':frame(),'d435':frame('d435')}
    with patch.object(evidence,'reference',return_value=(None,[])):
        result,images=evidence.build(frames)
    assert set(result['camera_evidence'])=={'d415','d435'}
    for camera,row in result['camera_evidence'].items():
        assert row['valid'] and row['revision']==camera+':r'
        red=row['visible_red_surface']
        assert red['valid_depth_pixels']>0
        assert red['corrected_optical_xyz_percentiles_m'][1][2]==pytest.approx(.49)
        assert red['rigid_correspondences_established'] is False
        assert not red['complete_target_geometry_established']
    assert {row['label'] for row in images}=={'current_d415_raw_depth_visualization','current_d435_raw_depth_visualization'}
    for camera,row in result['camera_evidence'].items():
        summary=result['decision_summary'][camera]
        assert summary['full_frame_valid_depth_fraction']==row['full_frame_depth']['valid_fraction']
        assert summary['red_surface']['valid_depth_fraction']==row['visible_red_surface']['valid_fraction']
        assert summary['red_surface']['valid_depth_pixels']==row['visible_red_surface']['valid_depth_pixels']
        assert summary['red_surface']['complete_target_geometry_established'] is False
    assert not result['cross_camera_synchronized'] and not result['point_cloud_fusion_performed']
    assert not result['execution_authorized']


def test_sparse_wrist_depth_reported_not_replaced_with_chest(evidence):
    f=frame('d435');f['depth_bytes']=np.zeros((20,24),dtype='<f4').tobytes()
    row,png=evidence.camera_analysis(f)
    assert row['valid'] and png
    assert row['visible_red_surface']['valid_depth_pixels']==0
    assert row['visible_red_surface']['corrected_optical_xyz_percentiles_m'] is None
    assert row['depth_visualization']['scale_raw_depth_m'] is None


def test_missing_camera_and_metadata_are_explicit(evidence):
    f=frame();f['components'].pop('rgbd_metadata')
    with patch.object(evidence,'reference',return_value=(None,[])):
        report,images=evidence.build({'d415':f})
    assert report['camera_evidence']['d415']['missing_reason']=='rgbd_or_color_missing'
    assert report['camera_evidence']['d435']['missing_reason']=='camera_not_captured'
    assert report['decision_summary']['d435']['valid'] is False
    assert report['decision_summary']['d435']['missing_reason']=='camera_not_captured'
    assert images==[]


def test_unknown_extrinsics_not_promoted_to_measured_target(evidence):
    f=frame();f['calibration_reference']['camera_serial_matches']=False
    row,_=evidence.camera_analysis(f)
    assert 'base_xyz_samples_m' not in row['visible_red_surface']
    assert row['calibration_reference']['extrinsics_independently_verified'] is False


def test_paired_gripper_mesh_envelopes_are_predicted_not_contacts(evidence):
    f=frame();tcp=evidence.model.forward([0.]*7)
    f['robot_evidence']={'tcp_pose':{'T_base_tcp':tcp.tolist()},
        'gripper':{'positions':[.04],'ros_stamp_ns':190}}
    result=evidence.fingers(f)
    assert result['available'] and len(result['nominal_envelopes'])==2
    assert not result['verified']
    assert all(row['observed_in_image'] is None for row in result['nominal_envelopes'])
    assert evidence.fingers(frame())['available'] is False


def make_reference(tmp_path,evidence):
    bundles=tmp_path/'runtime/skills';directory=bundles/'task';directory.mkdir(parents=True)
    state=tmp_path/'generated/j4_terminal_test';state.mkdir(parents=True)
    (state/'last_cartesian_state.json').write_text(json.dumps({'source':str(directory/'execution'),'driver_pid':7}))
    (directory/'execution').mkdir();(directory/'execution/result.json').write_text(json.dumps({'success':True}))
    ref={'source':'recorded_current_task_observation','replay':False,'driver_pid':7,'capture_received_unix_ns':100,
       'image_files':[], 'geometry':{'surface':{'normal_base':[0,0,1],'top_center_base_m':[.2,0,.35],
         'footprint_base_m':[[.175,-.025,.35],[.225,-.025,.35],[.225,.025,.35],[.175,.025,.35]]}}}
    path=directory/'decision_evidence_reference.json';path.write_text(json.dumps(ref))
    manifest={'driver_pid':7,'sha256':{'decision_evidence_reference':hashlib.sha256(path.read_bytes()).hexdigest()}}
    (directory/'bundle.json').write_text(json.dumps(manifest))
    frames={'d415':frame()};frames['d415']['robot_evidence']={'tcp_pose':{'T_base_tcp':np.eye(4).tolist()}}
    return bundles,frames,directory


def test_reference_conditional_geometry_and_provenance_not_stationarity(tmp_path,evidence):
    bundles,frames,_=make_reference(tmp_path,evidence)
    with patch('openarm_mcp.decision_evidence.ROOT',tmp_path),patch('openarm_mcp.decision_evidence.BUNDLES',bundles),patch.object(evidence,'driver_is_current',return_value=True):
        ref,images=evidence.reference(frames,None)
    assert images==[] and not ref['is_current_measurement']
    relation=ref['conditional_current_tcp_relations']['d415']
    assert relation['target_center_tcp_m_if_object_unchanged']==pytest.approx([.2,0,.325])
    assert relation['paired_revision']=='d415:r'
    assert ref['applicability'].startswith('unknown')


@pytest.mark.parametrize('fault',['different_driver','replay','future_reference','hash','execution_failed','path'])
def test_bad_temporal_binding_cannot_supply_live_prior(tmp_path,evidence,fault):
    bundles,frames,directory=make_reference(tmp_path,evidence)
    if fault=='different_driver':
        p=tmp_path/'generated/j4_terminal_test/last_cartesian_state.json';data=json.loads(p.read_text());data['driver_pid']=8;p.write_text(json.dumps(data))
    elif fault=='replay':frames['d415']['source']='replay'
    elif fault=='future_reference':frames['d415']['components']['image']['received_unix_ns']=90
    elif fault=='hash':(directory/'decision_evidence_reference.json').write_text('{}')
    elif fault=='execution_failed':(directory/'execution/result.json').write_text('{"success": false}')
    with patch('openarm_mcp.decision_evidence.ROOT',tmp_path),patch('openarm_mcp.decision_evidence.BUNDLES',bundles),patch.object(evidence,'driver_is_current',return_value=True):
        with pytest.raises(ValueError):evidence.reference(frames,'../escape' if fault=='path' else 'task')


def test_extra_evidence_cache_memory_expiry_and_public_binary_exclusion():
    now=[0.];store=SnapshotStore(max_bytes=5000,ttl_seconds=1,clock=lambda:now[0])
    raw=b'pngbytes';sid=store.put({},decision_evidence={'source':'fixture'},evidence_images=[{'label':'depth','bytes':raw}])
    first=store.get(sid);first['decision_evidence']['source']='tampered'
    assert store.get(sid)['decision_evidence']['source']=='fixture'
    assert '_evidence_images' not in public_snapshot(store.get(sid))
    now[0]=2;assert store.get(sid)['age_exceeds_advisory_window'] and not store.get(sid)['cache_expired']
    with pytest.raises(AdapterError):SnapshotStore(max_bytes=10).put({},decision_evidence={},evidence_images=[{'bytes':raw*100}])


def test_conditional_pad_comparison_is_calculated_but_not_admission(evidence):
    f=frame();t=evidence.model.forward([0.]*7)
    f['robot_evidence']={'tcp_pose':{'T_base_tcp':t.tolist()},'gripper':{'positions':[.04],'ros_stamp_ns':190}}
    reference={'conditional_current_tcp_relations':{'d415':{
        'target_bounds_tcp_m_if_object_unchanged':[[-.025,-.025,-.025],[.025,.025,.025]]}}}
    with patch.object(evidence,'reference',return_value=(reference,[])):
        result,_=evidence.build({'d415':f})
    comparison=result['reference']['conditional_current_tcp_relations']['d415']['conditional_nominal_jaw_comparison']
    assert comparison['closing_axis']=='TCP Y'
    assert len(comparison['pad_xz_interval_overlaps_m'])==2
    assert not result['execution_authorized'] and not result['stationarity_verified']


def test_raw_depth_resource_is_not_changed_by_analysis(evidence):
    f=frame();before=f['depth_bytes']
    evidence.camera_analysis(f)
    assert f['depth_bytes'] is before


def test_cached_decision_context_and_image_order_not_refetched():
    from test_observation_tools import MockReader
    from openarm_mcp.observation_tools import ObservationTools
    class Builder:
        calls=0
        def build(self,frames,reference):
            self.calls+=1
            return {'camera_evidence':{c:{'revision':f['revision']} for c,f in frames.items()}},[
                {'label':'earlier_d415_rgb','mime_type':'image/jpeg','bytes':frames['d415']['image_bytes']}]
    reader=MockReader();service=ObservationTools(reader=reader);builder=Builder();service.decision_evidence=builder
    first,blocks=service.call('get_robot_snapshot',{'detail':'full'})
    assert first['decision_image_order']==['current_d415_rgb','current_d435_rgb','earlier_d415_rgb']
    assert len([b for b in blocks if b.type=='image'])==3
    again,_=service.call('get_robot_snapshot',{'snapshot_id':first['snapshot_id'],'detail':'full'})
    assert builder.calls==1 and len(reader.calls)==2
    assert again['decision_evidence']['camera_evidence']==first['decision_evidence']['camera_evidence']
    with pytest.raises(AdapterError):service.call('get_robot_snapshot',{'snapshot_id':first['snapshot_id'],'reference_bundle_id':'other'})


def test_depth_summary_exposes_both_cameras_target_region_not_only_full_frame(evidence):
    with patch.object(evidence,'reference',return_value=(None,[])):
        report,_=evidence.build({'d415':frame(),'d435':frame('d435')})
    for camera in ('d415','d435'):
        summary=report['decision_summary'][camera]
        full=report['camera_evidence'][camera]
        assert summary['red_surface']['valid_depth_fraction']==full['visible_red_surface']['valid_fraction']
        assert summary['red_surface']['valid_depth_pixels']>0
        assert summary['red_surface']['corrected_optical_xyz_percentiles_m']


def test_old_retained_file_alone_cannot_bind_a_dead_driver(tmp_path,evidence):
    bundles,frames,_=make_reference(tmp_path,evidence)
    with patch('openarm_mcp.decision_evidence.ROOT',tmp_path),patch('openarm_mcp.decision_evidence.BUNDLES',bundles),patch.object(evidence,'driver_is_current',return_value=False):
        with pytest.raises(ValueError,match='no_longer_running'):
            evidence.reference(frames,'task')


def test_hidden_right_finger_is_preserved_in_compact_decision_not_auto_readiness(evidence):
    from openarm_mcp.observation_tools import decision_metadata
    f=frame();t=evidence.model.forward([0.]*7)
    f['robot_evidence']={'tcp_pose':{'T_base_tcp':t.tolist()},'gripper':{'positions':[.04],'ros_stamp_ns':190}}
    reference={'conditional_current_tcp_relations':{'d415':{
        'target_bounds_tcp_m_if_object_unchanged':[[-.025,-.025,-.025],[.025,.025,.025]],
        'condition':'target unchanged must be assessed'}}}
    with patch.object(evidence,'reference',return_value=(reference,[])):
        report,_=evidence.build({'d415':f})
    report.pop('camera_evidence')  # Same compact response operation as snapshot.
    compact=decision_metadata({'decision_evidence':report})['decision_evidence']
    review=compact['closure_geometry_review'];jaw=review['camera_evidence']['d415']
    assert review['right_open_finger_visibility_required'] is False
    assert jaw['two_finger_model_available'] and jaw['measured_slide_m']==.04
    assert {r['side'] for r in jaw['finger_envelopes']}=={'left','right'}
    assert all(r['observed_in_image'] is None for r in jaw['finger_envelopes'])
    assert jaw['target_comparison_if_unchanged']
    assert review['grasp_ready'] is None and review['two_jaw_geometry_verified'] is None
    assert review['execution_authorized'] is False


def test_missing_measured_opening_is_explicit_not_replaced_by_visible_finger(evidence):
    f=frame()
    with patch.object(evidence,'reference',return_value=(None,[])):
        report,_=evidence.build({'d435':f})
    review=report['closure_geometry_review'];row=review['camera_evidence']['d435']
    assert not row['two_finger_model_available']
    assert 'paired_gripper_and_FK_geometry' in row['missing_evidence']
    assert review['grasp_ready'] is None
