"""Synthetic contract faults + real sealed RGB-D/pure geometry; no hardware."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest
from openarm_mcp.grasp_preview import GraspPreview,ROOT,SEALED,SESSION
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.replay_reader import ReplayReader
from openarm_mcp.errors import AdapterError


@pytest.fixture(scope='module')
def geometry():
    s=SnapshotStore();r=ReplayReader(s);a,_=r.call({'case_id':'target_identified'})
    return GraspPreview(s),a


def request(snapshot,strategy='auto',camera='d415',bbox=None):
    return dict(snapshot_id=snapshot['snapshot_id'],camera_name=camera,object_id='red_cube',
        strategy=strategy,bbox_1000=bbox or [500,500,780,800])


@pytest.mark.parametrize('strategy,count',[('top_down',4),('side',8),('oblique',24),('auto',36)])
def test_original_geometry_generates_families_without_promoting_accuracy(geometry,strategy,count):
    g,snapshot=geometry
    result=g.call('prepare_grasp_preview',request(snapshot,strategy))
    assert result['candidate_generated'] and len(result['candidates'])==count
    assert not any(result[k] for k in ('geometry_validated','motion_plan_validated','ready_for_execution','execution_authorized'))
    assert result['provenance']['extrinsics_independently_verified'] is False
    assert all(set(c['key_tcp_poses'])=={'pregrasp','grasp','lift'} for c in result['candidates'])
    assert g.preview.__module__=='planning.object_grasp'


@pytest.mark.parametrize('box',[[-1,1,20,50],[0,0,0,100],[100,2,10,20],[1,2,3],['x',1,2,3],[True,1,2,3]])
def test_invalid_regions_rejected(geometry,box):
    g,snapshot=geometry
    with pytest.raises(AdapterError):g.call('prepare_grasp_preview',request(snapshot,bbox=box))


def test_wrong_region_depth_empty_stale_and_missing_inputs(geometry):
    g,snapshot=geometry
    absent=g.call('prepare_grasp_preview',request(snapshot,bbox=[0,0,100,100]))
    assert not absent['candidate_generated'] and absent['failure_type']=='geometry_evidence_insufficient'
    original=g.store.get(snapshot['snapshot_id'])['frames']['d415']
    for missing in ['depth_bytes','joint_state','source']:
        frame=deepcopy(original)
        if missing=='depth_bytes':frame[missing]=None
        elif missing=='joint_state':frame['components'].pop(missing)
        else:frame[missing]='robot_bridge'
        sid=g.store.put({'d415':frame})
        result=g.call('prepare_grasp_preview',request({'snapshot_id':sid}))
        assert not result['candidate_generated'] and result['failure_type']=='observation_or_calibration_insufficient'
    frame=deepcopy(original);frame['depth_bytes']=b'\0'*len(frame['depth_bytes'])
    sid=g.store.put({'d415':frame});result=g.call('prepare_grasp_preview',request({'snapshot_id':sid}))
    assert not result['candidate_generated']


def test_captured_geometry_remains_analyzable_after_advisory_age(geometry):
    g,snapshot=geometry
    assert g.store.ttl==30
    with patch.object(g.store,'clock',return_value=g.store.clock()+31):
        result=g.call('prepare_grasp_preview',request(snapshot))
    assert 'snapshot_expired' not in result['blockers']
    assert result['candidate_generated'] and result['requires_execution_revalidation']
    assert not result['ready_for_execution']


def test_no_model_supplied_tcp_or_urls_and_no_unknown_candidate(geometry):
    g,snapshot=geometry
    with pytest.raises(AdapterError):g.call('prepare_grasp_preview',{**request(snapshot),'tcp':[0,0,0]})
    with pytest.raises(AdapterError):g.call('check_grasp_plan',{'preview_id':'not-captured','candidate_id':'0'})
    result=g.call('prepare_grasp_preview',request(snapshot))
    checked=g.call('check_grasp_plan',{'preview_id':result['preview_id'],'candidate_id':'invented'})
    assert checked['failure_type']=='candidate_not_found'


def test_frozen_frame_preserves_side_oblique_and_corrects_topdown_face_yaw(geometry):
    import numpy as np
    from planning.grasp_frames import grasp_candidates
    g,snapshot=geometry
    geom=json.loads((SESSION/'initial_observation/current_geometry.json').read_text())
    face=geom['faces']['d415'];corners=np.array(face['optical_preview']['corners_camera_m'])@g.base_camera[:3,:3].T+g.base_camera[:3,3]
    normal=g.base_camera[:3,:3]@np.array(face['normal_camera']);normal*=1 if normal[2]>0 else -1
    approach=-normal;y=corners[1]-corners[0];y-=approach*(y@approach);y/=np.linalg.norm(y)
    surface={'top_center_base_m':corners.mean(0),'normal_base':normal,'major_axis_base':y,
        'footprint_base_m':corners,'length_m':.05,'width_m':.05}
    cfg={'object_height_m':.05,'object_dimensions_m':[.05,.05,.05], 'pregrasp_clearance_above_top_m':.055,'lift_distance_m':.105,
        'approach_axis_tcp':[0,0,1],'closing_axis_tcp':[0,1,0],
        'contact_center':{'translation_tcp_m':[0,0,.0134202646484],'source':'urdf_derived','verified':False}}
    q=json.loads((SESSION/'initial_observation/d435.json').read_text())['joint_state']['position']
    saved=json.loads((SESSION/'initial_observation/d415_primary_geometry.json').read_text())['rows'][0]['grasp_candidates']
    mode='oblique' if len(saved)==24 else 'auto' if len(saved)==36 else 'top_down'
    rows,_=grasp_candidates(surface,cfg,g.model.forward(q),mode)
    assert len(rows)==len(saved)
    def descriptor(c):
        return tuple(c.get(k) for k in ('strategy','approach_tilt_deg','approach_azimuth_deg','tool_roll_deg','yaw_variant_deg'))
    current={descriptor(c):c for c in rows}
    assert set(current)=={descriptor(c) for c in saved}
    for old in saved:
        new=current[descriptor(old)]
        if old.get('strategy')!='top_down':
            for key in ('pregrasp','grasp','lift'):
                np.testing.assert_allclose(new['key_tcp_poses'][key],old['key_tcp_poses'][key],atol=1e-12)
        else:
            for key in ('pregrasp','grasp','lift'):
                np.testing.assert_allclose(new['contact_centers_base_m'][key],old['contact_centers_base_m'][key],atol=1e-12)
            closing=np.array(new['rotation_base_tcp'])@np.array(cfg['closing_axis_tcp'])
            assert max(abs(closing@y),abs(closing@np.cross(normal,y)))>1-1e-12
            assert new['yaw_reference']=='observed_box_side_face_axes'


def test_process_guard_survives_pure_geometry_preload():
    code='''
import socket,subprocess,sys
from openarm_mcp.grasp_preview import preload_geometry
from openarm_mcp.contracts import install_readonly_boundary
from openarm_mcp.errors import BoundaryViolation
preload_geometry();install_readonly_boundary()
for op in (lambda:socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW),lambda:subprocess.run(['true']),lambda:__import__('task_runtime.executor'),lambda:__import__('rclpy')):
 try:op()
 except BoundaryViolation:pass
 else:raise AssertionError('unsafe operation allowed')
assert 'task_runtime.executor' not in sys.modules
'''
    r=subprocess.run([sys.executable,'-I','-c',code],capture_output=True,text=True,timeout=20)
    assert r.returncode==0,r.stderr


def test_isolated_launch_and_worker_have_no_execution_entry_points():
    import ast
    base=ROOT/'integrations/codex_openarm_mcp/planning_worker'
    launch=(base/'isolated_moveit.launch.py').read_text()
    assert "allow_trajectory_execution=False" in launch
    assert "ROS_DOMAIN_ID') != '73'" in launch
    assert "MoveGroupMoveAction" in launch and "MoveGroupExecuteTrajectoryAction" in launch
    tree=ast.parse((base/'server.py').read_text())
    denied={'ActionClient','create_publisher','execute','submit','send_goal_async','system','Popen'}
    for n in ast.walk(tree):
        if isinstance(n,ast.Call):
            assert not (isinstance(n.func,ast.Attribute) and n.func.attr in denied)
            assert not (isinstance(n.func,ast.Name) and n.func.id in denied)
    source=(base/'server.py').read_text()
    assert "'/openarm_mcp_planning/'" in source
    assert 'GetMotionPlan' in source and 'ApplyPlanningScene' in source


def test_camera_projection_matches_existing_multi_camera_geometry_contract():
    from openarm_mcp.skill_reader import valid_parameters
    assert valid_parameters('prepare_grasp',dict(camera_id='d415',bbox_1000=[100,200,300,400],semantic_target_id='red_cube',grasp_strategy='auto'))
    assert valid_parameters('prepare_grasp',dict(camera_id='d435',bbox_1000=[100,200,300,400],semantic_target_id='red_cube',grasp_strategy='oblique'))


def test_same_frame_support_candidates_keep_raw_immutable(geometry):
    g, snapshot = geometry
    before = g.call('prepare_grasp_preview', request(snapshot, 'top_down'))
    combined = g.call('prepare_grasp_preview', {
        **request(snapshot, 'top_down'), 'support_region_1000': [350,350,950,950],
        'support_reason': 'Replay cube visibly resting on surrounding table; independently depth checked.'})
    assert before['support_summary']['status'] == 'not_requested'
    info = combined['support_summary']
    assert info['status'] == 'hypothesis' and not info['execution_authorized']
    assert info['candidate_counts'] == {'raw':4,'support_constrained':4}
    assert 'rotation_delta_deg' in info['differences']
    assert combined['support_comparison']['accepted']
    assert before['geometry_evidence']['surface'] == combined['support_comparison']['original_surface']
    assert {c['pose_estimate_kind'] for c in combined['candidates']} == {'raw','support_constrained'}
    assert len(combined['candidates']) == 8
    assert abs(combined['support_comparison']['support_bottom_min_signed_mm']) < 1e-8
    assert not combined['ready_for_execution']


def test_live_diagnostic_requires_explicit_mode_and_same_message_gripper(geometry):
    g, snapshot = geometry
    frame = deepcopy(g.store.get(snapshot['snapshot_id'])['frames']['d415'])
    frame['source'] = 'robot_bridge'
    frame['components']['image']['camera_serial'] = '035622061159'
    sid = g.store.put({'d415': frame})
    args = request({'snapshot_id':sid}, 'top_down')
    assert not g.call('prepare_grasp_preview', {**args, 'calibration_mode':'sealed_replay'})['candidate_generated']
    r = g.call('prepare_grasp_preview', {**args, 'calibration_mode':'historical_reference_diagnostic'})
    assert 'same_message_gripper_evidence_missing' in r['blockers']
    frame['robot_evidence'] = {'gripper': {'source':'synthetic_test_fixture'}}
    sid = g.store.put({'d415':frame})
    r = g.call('prepare_grasp_preview', {**request({'snapshot_id':sid},'top_down'), 'calibration_mode':'historical_reference_diagnostic'})
    assert r['candidate_generated']
    assert r['artifact_kind'] == 'current_observation_unverified_calibration_diagnostic'
    assert not r['calibration_reference']['usable_as_current_verified_extrinsics']
    assert not r['ready_for_execution']
    all_families = g.call('prepare_grasp_preview', {**request({'snapshot_id':sid},'auto'), 'calibration_mode':'historical_reference_diagnostic'})
    assert all('approach_azimuth_deg' in c and 'tool_roll_deg' in c
               for c in all_families['candidates'] if c['strategy'] in ('oblique','side'))


def test_approved_working_live_default_and_mismatch(geometry):
    g, snapshot = geometry
    frame = deepcopy(g.store.get(snapshot['snapshot_id'])['frames']['d415'])
    frame['source'] = 'robot_bridge'
    frame['components']['image']['camera_serial'] = '035622061159'
    frame['robot_evidence'] = {'gripper': {'source':'synthetic_test_fixture'}}
    sid = g.store.put({'d415':frame})
    result = g.call('prepare_grasp_preview', request({'snapshot_id':sid}))
    assert result['candidate_generated']
    assert result['artifact_kind'] == 'current_observation_experiment_working_calibration'
    assert result['calibration_reference']['approved_for_experiment']
    assert not result['calibration_reference']['extrinsics_independently_verified']
    assert not result['ready_for_execution']
    frame['components']['image']['camera_serial'] = 'different_device'
    sid = g.store.put({'d415':frame})
    assert 'camera_serial_mismatch' in g.call('prepare_grasp_preview', request({'snapshot_id':sid}))['blockers']
    with patch.object(Path, 'read_text', side_effect=FileNotFoundError):
        reference, error = g.working_calibration(frame)
    assert reference is None and error == 'working_calibration_missing_or_invalid'


def test_working_dual_live_preserves_per_camera_transforms(geometry):
    g, snapshot = geometry
    snapshot, _ = ReplayReader(g.store).call({'case_id':'target_identified'})
    original = g.store.get(snapshot['snapshot_id'])['frames']['d415']
    frames = {}
    for camera, serial in [('d415','035622061159'),('d435','216322071123')]:
        frame = deepcopy(original)
        frame.update(camera_name=camera, source='robot_bridge')
        frame['components']['image']['camera_serial'] = serial
        frame['robot_evidence'] = {'gripper':{'source':'synthetic_test_fixture'}}
        frames[camera] = frame
    sid = g.store.put(frames)
    # Same sealed pixels deliberately test routing only, not real dual-camera accuracy.
    result = g.call('prepare_grasp_preview', dict(snapshot_id=sid, camera_name='auto',
        object_id='red_cube', strategy='auto', camera_regions={
            c:{'bbox_1000':[500,500,780,800]} for c in frames}))
    evidence = result['dual_camera_evidence']['per_camera']
    assert evidence['d415']['provenance']['T_base_camera'] != evidence['d435']['provenance']['T_base_camera']
    assert not result['execution_authorized']
    config = json.loads((ROOT/'integrations/codex_openarm_mcp/working_calibration.json').read_text())
    config['source_files_sha256'] = {}
    with patch.object(Path, 'read_text', return_value=json.dumps(config)):
        reference, error = g.working_calibration(frames['d415'])
    assert reference is None and error == 'working_calibration_source_mismatch'


def test_support_fields_and_rejection_summary():
    from openarm_mcp.grasp_preview import schema, support_summary
    p = schema('prepare_grasp_preview')['properties']
    for region in p['camera_regions']['properties'].values():
        for key in ('support_region_1000', 'support_reason'):
            assert region['properties'][key] == p[key]
        assert 'tabletop' in region['properties']['support_region_1000']['description']
    info = support_summary([{'pose_estimate_kind':'raw'}], {'rejection_reasons':['bad_plane']}, True)
    assert info['status'] == 'unavailable' and info['reasons'] == ['bad_plane']
    assert info['candidate_counts'] == {'raw':1, 'support_constrained':0}
