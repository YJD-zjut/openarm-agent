"""Exercise the startup script with mocked hardware startup and ROS CLI."""
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest


@pytest.mark.parametrize('already_loaded',[False,True])
def test_startup_loads_only_missing_inactive_jtc(monkeypatch,tmp_path,already_loaded):
    startup=Mock()
    monkeypatch.setitem(sys.modules,'j4_terminal_test',SimpleNamespace(run=Mock(),startup=startup))
    # The script's normal log directory creation is redirected only in this test.
    monkeypatch.setattr(Path,'mkdir',lambda *args,**kwargs:None)
    command=Mock(side_effect=[SimpleNamespace(stdout='right_joint_trajectory_controller inactive' if already_loaded else '') ,SimpleNamespace(returncode=0)])
    monkeypatch.setattr('subprocess.run',command)
    runpy.run_path(str(Path(__file__).resolve().parents[3]/'scripts/start_measured_gripper.py'),run_name='__main__')
    startup.assert_called_once()
    assert command.call_count==(1 if already_loaded else 2)
    if not already_loaded:
        assert command.call_args.args[0][-1]=='--inactive'
