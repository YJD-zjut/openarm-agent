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
    (h.out/'runtime_correction_corridor.json').write_text('{"passed":true}')
    (tmp_path/'bundle').mkdir()
    h.export_prepared(tmp_path/'bundle/prepared_correction')
    args.output=tmp_path/'execute';e=HardwareHooks(args,np.eye(4))
    e.preparation_sources=h.preparation_sources;e.planning_scene_signature=lambda:'scene'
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
