from concurrent.futures import Future
from types import SimpleNamespace
import time

import numpy as np
import pytest

from scripts.probe_wrist_local_jacobian import Probe


def gate(valid=None):
    node=object.__new__(Probe)
    t=np.eye(4)
    t[2,3]=.42
    state={"q":[0.]*7,"tcp_matrix":t.tolist()}
    node.snapshot=lambda:state
    node.servo_origin=t.copy()
    node.servo_target=t.copy()
    node.servo_trace=[]
    node.validation_expiries=0
    node.reference=[0.]*7
    node.reference_received=time.monotonic()
    node.response_allows=lambda candidate,state:True
    calls=[]
    def publish(q,target):
        calls.append((q.copy(),target.copy()))
    node.persistent=SimpleNamespace(publish=publish,commanded_joints=np.zeros(7))
    future=Future()
    if valid is not None:future.set_result(SimpleNamespace(valid=valid))
    node.servo_pending={"started":time.monotonic(),"futures":[future],
                        "stop":np.zeros(7),"q":np.zeros(7),"target":t.copy()}
    return node,state,calls,future


def test_no_command_before_collision_response():
    node,_,calls,_=gate()
    node.servo_tick()
    assert not calls


def test_collision_rejection_never_publishes():
    node,_,calls,_=gate(False)
    with pytest.raises(RuntimeError,match="collision"):
        node.servo_tick()
    assert not calls


def test_checked_command_can_publish():
    node,_,calls,_=gate(True)
    node.servo_tick()
    assert len(calls)==1
    assert node.servo_pending is None


def test_actual_z_excursion_stops_before_publication():
    node,state,calls,_=gate(True)
    state["tcp_matrix"][2][3]+=.003
    with pytest.raises(RuntimeError,match="actual pose"):
        node.servo_tick()
    assert not calls


def test_stale_collision_result_stops_before_publication():
    node,_,calls,_=gate(True)
    node.servo_pending["started"]-=1
    node.servo_tick()
    assert not calls
    assert node.servo_pending is None
    assert node.validation_expiries==1


def test_repeated_expiries_stop_before_publication():
    node,_,calls,_=gate(True)
    node.servo_pending["started"]-=1
    node.validation_expiries=2
    with pytest.raises(RuntimeError,match="repeatedly timed out"):
        node.servo_tick()
    assert not calls


def test_reference_gap_cannot_grow_unchecked():
    node,_,calls,_=gate(True)
    node.servo_pending["stop"][0]=.026
    with pytest.raises(RuntimeError,match="reference gap"):
        node.servo_tick()
    assert not calls


def test_response_wait_discards_pending_command_without_publication():
    node,_,calls,_=gate(True)
    node.response_allows=lambda candidate,state:False
    node.persistent.filtered_velocity=np.ones(7)
    node.servo_tick()
    assert not calls
    assert node.servo_pending is None
    assert np.array_equal(node.persistent.filtered_velocity,np.zeros(7))
