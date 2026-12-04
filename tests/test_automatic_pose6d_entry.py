"""CLI routing tests; no ROS nodes, CAN, or robot commands."""
import runpy,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest
ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'scripts/execute_reviewed_pregrasp_moveit.py'
def test_incomplete_request_cannot_move_or_create_claim(tmp_path):
    out=tmp_path/'out'
    with patch.object(sys,'argv',[str(SCRIPT),str(tmp_path/'plan.json'),str(out)]),patch('subprocess.run') as run:
        with pytest.raises(SystemExit) as e:runpy.run_path(str(SCRIPT),run_name='__main__')
    assert e.value.code==2 and not out.exists()
    run.assert_not_called()
def test_default_routes_to_full_chain_once(tmp_path):
    args=[str(SCRIPT),'plan.json',str(tmp_path/'out'),'--goal','goal.json','--review','review.json']
    with patch.object(sys,'argv',args),patch('subprocess.run',return_value=SimpleNamespace(returncode=0)) as run:
        with pytest.raises(SystemExit) as e:runpy.run_path(str(SCRIPT),run_name='__main__')
    assert e.value.code==0
    run.assert_called_once()
    cmd=run.call_args[0][0]
    assert Path(cmd[1]).name=='execute_moveit_then_pose6d.py'
    assert '--execute' in cmd and '--goal' in cmd and '--review' in cmd
    assert '--trajectory-only' not in cmd

def test_chain_internal_trajectory_stage_does_not_recurse(tmp_path):
    import importlib.util
    spec=importlib.util.spec_from_file_location('adapter_entry',ROOT/'scripts/execute_moveit_then_pose6d.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    hook=module.HardwareHooks(SimpleNamespace(output=tmp_path,plan=tmp_path/'plan.json'),None)
    (tmp_path/'moveit').mkdir();(tmp_path/'moveit/execution.json').write_text('{"success":true,"moveit_error_code":1}')
    with patch.object(hook,'command') as call:result=hook.moveit()
    assert result['success']
    assert '--trajectory-only' in call.call_args[0][0]


@pytest.mark.parametrize('deviation,accepted',[(.0065,True),(.0099,True),(.01,False),(.0101,False)])
def test_user_approved_measured_start_tolerance(tmp_path,deviation,accepted):
    import importlib.util,json,numpy as np
    spec=importlib.util.spec_from_file_location('start_policy_test',ROOT/'scripts/execute_moveit_then_pose6d.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    plan=tmp_path/'plan.json';plan.write_text(json.dumps({'command_continuity':{'actual_start':[0.]*7},'points':[{'positions':[0.]*7}]}))
    h=module.HardwareHooks(SimpleNamespace(output=tmp_path,plan=plan),np.eye(4))
    observed={'joint_state':{'position':[0.]*6+[deviation]}}
    model=SimpleNamespace(forward=lambda q:np.eye(4))
    with patch.object(h,'snapshot',return_value=observed),patch('controllers.serial_chain_kinematics.SerialChainKinematics.from_urdf_file',return_value=model):
        if accepted:assert h.preflight() is observed
        else:
            with pytest.raises(RuntimeError,match='trajectory_start_changed'):h.preflight()
