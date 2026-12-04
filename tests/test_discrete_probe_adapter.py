from types import SimpleNamespace
import time

import numpy as np
import pytest
from sensor_msgs.msg import JointState

import scripts.probe_wrist_local_jacobian as module


def adapter(tmp_path, monkeypatch, valid):
    node=object.__new__(module.Probe)
    node.folder=tmp_path
    node.names=[f"joint{i}" for i in range(7)]
    state={"q":[0.]*7,"tcp_matrix":np.eye(4).tolist(),"ros_timestamp":1.}
    node.stable=lambda **kwargs:state
    node.snapshot=lambda:state
    node.reference=[.001]*7
    node.reference_received=time.monotonic()
    node.msg=JointState(name=node.names,position=[0.]*7)
    node.kin=SimpleNamespace(within_limits=lambda q,margin:True,
                             forward=lambda q:np.eye(4))
    collision_token=object()
    action_token=object()
    sent=[]
    node.validity=SimpleNamespace(wait_for_service=lambda **kwargs:True,
                                  call_async=lambda req:collision_token)
    node.action=SimpleNamespace(wait_for_server=lambda **kwargs:True,
        send_goal_async=lambda goal:sent.append(goal) or action_token)
    node.await_future=lambda token,timeout: (SimpleNamespace(valid=valid)
        if token is collision_token else SimpleNamespace(accepted=False))
    monkeypatch.setattr(module,"solve_probe_ik",lambda *args:np.full(7,.002))
    return node,sent


def test_collision_failure_blocks_discrete_trajectory(tmp_path,monkeypatch):
    node,sent=adapter(tmp_path,monkeypatch,False)
    with pytest.raises(RuntimeError,match="Physical probes suspended"):
        node.discrete_move(np.array([.002,0,0]),np.eye(3))
    assert not sent


def test_retired_support_offset_adapter_never_sends(tmp_path,monkeypatch):
    node,sent=adapter(tmp_path,monkeypatch,True)
    with pytest.raises(RuntimeError,match="Physical probes suspended"):
        node.discrete_move(np.array([.002,0,0]),np.eye(3))
    assert not sent


def test_stale_reference_prevents_any_discrete_command(tmp_path,monkeypatch):
    node,sent=adapter(tmp_path,monkeypatch,True)
    node.reference_received-=1
    with pytest.raises(RuntimeError,match="Physical probes suspended"):
        node.discrete_move(np.array([.002,0,0]),np.eye(3))
    assert not sent
