"""Offline production-reference and reuse checks; no ROS or robot commands."""
import sys
import json
from types import SimpleNamespace
from pathlib import Path
import numpy as np
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from prepare_fixed_pose_reference import plan


class LinearModel:
    lower_bounds=np.full(7,-3.);upper_bounds=np.full(7,3.)
    def forward(self,q):
        t=np.eye(4);t[:3,3]=q[:3];return t
    def numerical_jacobian(self,q):return np.eye(6,7)


@pytest.mark.parametrize('seconds',[8,24])
def test_outbound_reference_is_exact_legacy_prefix(seconds):
    old_stats={};new_stats={}
    kw=dict(model=LinearModel(),start=np.zeros(7),displacement=np.array([.01,.005,.02]),motion_seconds=seconds)
    old=plan(**kw,diagnostics=old_stats)
    new=plan(**kw,outbound_only=True,diagnostics=new_stats)
    np.testing.assert_array_equal(new,old[old[:,0]<=8+seconds+1e-9])
    assert new_stats['samples']<old_stats['samples']
    assert new_stats['ik_iterations']<old_stats['ik_iterations']


def cached_hooks(tmp_path):
    from execute_moveit_then_pose6d import HardwareHooks
    import yaml
    args=SimpleNamespace(output=tmp_path/'prepare',driver_pid=7,motion_seconds=8)
    h=HardwareHooks(args,np.eye(4));h.duration=16.;h.preparation_scene='scene'
    h.preparation_sources=lambda:{'source':'hash'}
    np.savetxt(h.out/'reference.csv',np.c_[[0.,16.],np.zeros((2,7))],delimiter=',',header='time_s,q1,q2,q3,q4,q5,q6,q7',comments='')
    (h.out/'bound.yaml').write_text(yaml.safe_dump({'cartesian_position_outer_loop':{'ros__parameters':{}}}))
    (h.out/'correction_binding.json').write_text(json.dumps({'actual_rad':[0.]*7,'wire_rad':[0.]*7}))
    (h.out/'runtime_correction_corridor.json').write_text('{"passed":true,"other_joint_positions":{"finger":0.044}}')
    (tmp_path/'bundle').mkdir()
    h.export_prepared(tmp_path/'bundle/prepared_correction')
    args.output=tmp_path/'execute';e=HardwareHooks(args,np.eye(4))
    e.preparation_sources=h.preparation_sources;e.planning_scene_signature=lambda:'scene'
    e.current_other_joint_positions=lambda:{'finger':.044}
    checks=[]
    e.check_live_correction_corridor=lambda n,s:checks.append(e._current_sample_only)
    return e,tmp_path/'bundle/prepared_correction',checks


def test_bundle_preparation_reuse_checks_only_new_actual_sample(tmp_path):
    e,path,checks=cached_hooks(tmp_path)
    assert e.reuse_prepared(path,{'driver_pid':7,'actual_q':[0.]*7,'wire_q':[0.]*7})
    assert checks==[True]
    assert json.loads((e.out/'preparation_reuse.json').read_text())['full_prepare_count']==0


@pytest.mark.parametrize('change',['actual','wire','scene','file','source','driver'])
def test_preparation_reuse_invalidates_affected_inputs(tmp_path,change):
    e,path,checks=cached_hooks(tmp_path);current={'driver_pid':7,'actual_q':[0.]*7,'wire_q':[0.]*7}
    if change=='actual':current['actual_q'][0]=.003
    if change=='wire':current['wire_q'][0]=.001
    if change=='scene':e.planning_scene_signature=lambda:'other'
    if change=='file':(path/'reference.csv').write_text('changed')
    if change=='source':e.preparation_sources=lambda:{'source':'new'}
    if change=='driver':current['driver_pid']=8
    assert not e.reuse_prepared(path,current)
    assert checks==[]


def test_adaptive_timing_preserves_endpoints_and_reference_limits():
    from planning.compensation_aware_reference import retime_outbound,reference_peaks
    model=LinearModel();r=plan(model,np.zeros(7),np.array([.001,0,0]),motion_seconds=8,
                             outbound_only=True,start_hold=0.)
    envelope=json.loads((ROOT/'config/pose6d_timing_envelope.json').read_text())
    new,e=retime_outbound(model,r,8,envelope)
    assert .04<=e['motion_seconds']<8.
    np.testing.assert_allclose(new[0,1:],r[0,1:],atol=1e-12)
    np.testing.assert_allclose(new[-1,1:],r[-1,1:],atol=1e-12)
    assert e['after']['joint_velocity_rad_s']<=envelope['joint_reference_speed_rad_s']+1e-10
    assert e['after']['joint_acceleration_rad_s2']<=envelope['joint_reference_acceleration_rad_s2']+1e-10
    assert e['after']['linear_velocity_m_s']<=envelope['cartesian_reference_speed_m_s']+1e-10
    assert new[-1,0]==pytest.approx(e['motion_seconds']+6.)


@pytest.mark.parametrize('valid',[True,False])
def test_real_execution_adapter_reuses_or_rebuilds_once(tmp_path,monkeypatch,valid):
    from unittest.mock import Mock
    from task_runtime.subprocess_adapter import ExistingFrozenCorrection
    hooks=Mock();hooks.goal=np.eye(4);hooks.reuse_prepared.return_value=valid
    hooks.correct.return_value={'completed':True,'guard_fault':None}
    hooks.assess.return_value={'arrived':True}
    monkeypatch.setattr('execute_moveit_then_pose6d.HardwareHooks',Mock(return_value=hooks))
    correction=ExistingFrozenCorrection(ROOT,tmp_path,None,lambda:{'driver_pid':1,'wire_q':[0.]*7},
        config=Path('config'),binary=Path('binary'),acceptance={'position_tolerance_mm':3.,'orientation_tolerance_deg':1.})
    result=correction({'goal':np.eye(4).tolist(),'motion_seconds':8,'adaptive_timing':True},
        {'request':{'request_id':'fixture'},'results':[],'prepared_correction':tmp_path/'cached'})
    assert result['status']=='succeeded'
    assert hooks.prepare.call_count==(0 if valid else 1)
    hooks.correct.assert_called_once()


def test_nominal_endpoint_hint_is_independently_checked_before_reuse():
    from planning.compensation_aware_reference import bounded_reference
    model=LinearModel();model.within_limits=lambda q:bool(np.all(abs(q)<=3))
    goal=np.eye(4);goal[:3,3]=[.01,.02,.03]
    endpoint=np.r_[goal[:3,3],np.zeros(4)]
    r,e=bounded_reference(model,np.zeros(7),np.zeros(7),goal,endpoint_hint=endpoint)
    assert e['solver_attempts'][0]['initialization']=='prepared_endpoint'
    assert e['solver_attempts'][0]['evaluations']==0
    np.testing.assert_allclose(model.forward(r[-1,1:]),goal,atol=1e-10)
    invalid=np.full(7,.5)
    r,e=bounded_reference(model,np.zeros(7),np.zeros(7),goal,endpoint_hint=invalid)
    assert e['solver_attempts'][0]['evaluations']>0


def test_changed_finger_rechecks_entire_path_not_false_scene_change(tmp_path):
    e,path,checks=cached_hooks(tmp_path)
    e.current_other_joint_positions=lambda:{'finger':.044016}
    assert e.reuse_prepared(path,{'driver_pid':7,'actual_q':[0.]*7,'wire_q':[0.]*7})
    assert checks==[False]


def test_collision_context_separates_feedback_but_preserves_real_changes():
    from copy import deepcopy
    from execute_moveit_then_pose6d import collision_scene_context
    scene={'robot_state':{'joint_state':{'name':['finger'],'position':[.04382961699213903]},
                          'attached_collision_objects':[]},
           'world':{'collision_objects':[{'id':'front_table','pose':[1,2,3]}]},
           'allowed_collision_matrix':{'entry_values':[]},'transforms':[]}
    tick=deepcopy(scene);tick['robot_state']['joint_state']['position']=[.043845645376484305]
    assert collision_scene_context(scene)==collision_scene_context(tick)
    for key in ('world','allowed_collision_matrix','transforms'):
        changed=deepcopy(scene);changed[key]={'changed':True}
        assert collision_scene_context(scene)!=collision_scene_context(changed)
    changed=deepcopy(scene);changed['robot_state']['attached_collision_objects']=[{'id':'cube'}]
    assert collision_scene_context(scene)!=collision_scene_context(changed)


@pytest.mark.parametrize("nominal_matches",[None,True,False])
def test_verification_lift_prefers_cartesian_when_nominal_cannot_be_reused(tmp_path,monkeypatch,nominal_matches):
    from execute_moveit_then_pose6d import HardwareHooks
    from unittest.mock import Mock
    import sys
    monkeypatch.setitem(sys.modules,"run_right_pose6d_steps",SimpleNamespace(capture=lambda *a:(np.zeros(7),np.zeros(7))))
    model=LinearModel()
    model.within_limits=lambda q:bool(np.all(abs(q)<=3))
    goal=np.eye(4);goal[2,3]=.01
    config=tmp_path/'config.yaml'
    config.write_text((ROOT/'config/moveit_pose6d_frozen.yaml').read_text())
    args=SimpleNamespace(output=tmp_path/'output',driver_pid=7,motion_seconds=8,
        adaptive_timing=True,verification_lift=True,endpoint_hint=[0,0,.01,0,0,0,0],
        config=config,check_live_corridor=True,position_tolerance_mm=3,orientation_tolerance_deg=1)
    if nominal_matches is not None:
        from planning.compensation_aware_reference import bounded_reference
        start=np.zeros(7)
        if not nominal_matches:start[0]=.001
        reference,_=bounded_reference(model,start,start,goal,motion_seconds=8,start_hold=0,end_hold=0)
        args.nominal_reference_path=tmp_path/'nominal.csv'
        np.savetxt(args.nominal_reference_path,reference,delimiter=',')
    h=HardwareHooks(args,goal);h.model=model;h.retained=np.zeros(7)
    h.planning_scene_signature=lambda:'scene'
    h.check_live_correction_corridor=Mock()
    import prepare_fixed_pose_reference
    cartesian=Mock(wraps=prepare_fixed_pose_reference.plan)
    monkeypatch.setattr(prepare_fixed_pose_reference,'plan',cartesian)
    h.prepare(goal)
    data=json.loads((h.out/'reference_generation.json').read_text())
    assert data['nominal_reference_reused'] is (nominal_matches is True)
    assert cartesian.call_count==(0 if nominal_matches is True else 1)
    h.check_live_correction_corridor.assert_called_once()


def test_recorded_lift_keeps_continuous_ik_and_bounded_retiming():
    from prepare_fixed_pose_reference import SerialChainKinematics
    from planning.compensation_aware_reference import retime_outbound

    sample=json.loads((ROOT/'tests/fixtures/openarm_lift_20261209_anchor.json').read_text())
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    actual=np.asarray(sample['actual'])
    goal=np.asarray(sample['goal'])
    reference=plan(model,actual,goal[:3,3]-model.forward(actual)[:3,3],
                   motion_seconds=24,goal_rotation=goal[:3,:3],outbound_only=True,
                   start_hold=0,end_hold=6)
    # Regression for the recorded 0.04846 rad discontinuity. Test-only bounds.
    assert np.max(np.abs(np.diff(reference[:,1:],axis=0))) < .002
    retimed,info=retime_outbound(model,reference,24,json.loads((ROOT/'config/pose6d_timing_envelope.json').read_text()))
    assert info['motion_seconds']==pytest.approx(18.16,abs=.12)
    assert len(retimed)<1300
    command=retimed[:,1:]+np.asarray(sample['wire'])-actual
    assert np.all(command>=model.lower_bounds) and np.all(command<=model.upper_bounds)
