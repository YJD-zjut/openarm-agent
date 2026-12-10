"""Mock ROS read-only validity replies; never create a real node."""
import importlib.util
import sys
from types import SimpleNamespace as S,ModuleType
from pathlib import Path
from unittest.mock import Mock
import numpy as np
import pytest


@pytest.mark.parametrize("timeout",[False,True])
def test_corridor_keeps_complete_joint_message_and_returns_contact_location(tmp_path,monkeypatch,timeout):
    path=Path(__file__).resolve().parents[1]/'scripts/execute_moveit_then_pose6d.py'
    spec=importlib.util.spec_from_file_location('corridor_test_script',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    names=[f'openarm_right_joint{i}' for i in range(1,8)]
    complete=S(name=names,position=[0.]*7);partial=S(name=['openarm_right_finger_joint1'],position=[.04])
    callback=[];requests=[];node=Mock()
    node.create_subscription.side_effect=lambda typ,topic,fn,qos:(callback.append(fn),fn(complete))
    contact=S(contact_body_1='finger',contact_body_2='cube',position=S(x=1.,y=2.,z=3.),normal=S(x=0.,y=0.,z=1.),depth=.0002,header=S(frame_id='base'))
    client=Mock();client.wait_for_service.return_value=True
    def call(req):
        requests.append(req);reply=S(valid=len(requests)==1,contacts=[] if len(requests)==1 else [contact])
        return S(done=lambda:not timeout,result=lambda:None if timeout else reply)
    client.call_async.side_effect=call;node.create_client.return_value=client
    ros=ModuleType('rclpy');ros.ok=lambda:True
    ros.spin_until_future_complete=lambda *a,**k:callback[0](partial)
    rosnode=ModuleType('rclpy.node');rosnode.Node=lambda name:node
    srv=ModuleType('moveit_msgs.srv');srv.GetStateValidity=S(Request=lambda:S(robot_state=S()))
    sensor=ModuleType('sensor_msgs.msg');sensor.JointState=object
    for name,value in [('rclpy',ros),('rclpy.node',rosnode),('moveit_msgs.srv',srv),('sensor_msgs.msg',sensor)]:monkeypatch.setitem(sys.modules,name,value)
    h=object.__new__(m.HardwareHooks);h.out=tmp_path
    with pytest.raises(RuntimeError,match='check_timeout' if timeout else 'corridor_collision'):h.check_live_correction_corridor(np.array([[0.]*7,[.01]*7]),np.array([[0.]*7,[.01]*7]))
    import json
    result=json.loads((tmp_path/'runtime_correction_corridor.json').read_text())
    assert all(req.robot_state.joint_state.name==names for req in requests)
    assert result['unique_physical_sample_count']==2
    assert result['request_timeout_s']==3
    if timeout:
        assert result['checked']==0 and len(result['requests'])==1
        assert result['requests'][0]['response_received'] is False
        assert result['collision_result']=='not_completed_no_collision_verdict'
        return
    assert result['contact_details'][0]['depth_m']==.0002
    assert result['failed_sample_matches']=={'nominal':[1],'seeded_command':[1]}
    assert result['motion_commands']==0


def test_mit_bias_is_not_a_physical_collision_configuration():
    path=Path(__file__).resolve().parents[1]/'scripts/execute_moveit_then_pose6d.py'
    spec=importlib.util.spec_from_file_location('physical_reference_test',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    nominal=np.array([[0.]*7,[.1]*7]);commands=nominal+.05;actual=np.array([-.01]*7)
    samples=m.physical_reference_samples(nominal,commands,actual)
    assert len(samples)==3
    assert any(np.allclose(q,actual) for q in samples)
    assert all(any(np.allclose(q,p) for p in samples) for q in nominal)
    assert not any(np.allclose(q,commands[-1]) for q in samples)
    with pytest.raises(ValueError):m.physical_reference_samples(nominal,commands[:1],actual)



def test_physical_samples_keep_exact_support_start_not_rounded_proxy():
    path=Path(__file__).resolve().parents[1]/'scripts/execute_moveit_then_pose6d.py'
    spec=importlib.util.spec_from_file_location('exact_physical_samples_test',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    # Actual failed sample was a rounded copy of this planned start.
    actual=np.array([.7768749523456,.5674448768123,-1.1598764019226,1.3811322194345,.6353475242345,.7600900282345,-1.1976424811234])
    nominal=np.stack([actual,actual+.01]);before=nominal.copy()
    samples=m.physical_reference_samples(nominal,nominal+.02,actual)
    assert any(np.array_equal(q,actual) for q in samples)
    assert not any(np.array_equal(q,np.round(actual,10)) for q in samples)
    np.testing.assert_array_equal(nominal,before)
    assert len(samples)==2
