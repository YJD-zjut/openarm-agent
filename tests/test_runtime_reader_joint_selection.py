"""Partial publisher messages must not overwrite a full planning state."""
import sys
from pathlib import Path
from types import SimpleNamespace as S,ModuleType
from unittest.mock import Mock,patch


def test_partial_joint_message_preserves_complete_right_state(tmp_path,monkeypatch):
    import json
    from task_runtime.runtime_reader import PassiveRuntimeReader
    sensor=ModuleType('sensor_msgs.msg');sensor.JointState=object
    convert=ModuleType('rosidl_runtime_py.convert');convert.message_to_ordereddict=lambda msg:{'name':msg.name,'position':msg.position}
    monkeypatch.setitem(sys.modules,'sensor_msgs.msg',sensor);monkeypatch.setitem(sys.modules,'rosidl_runtime_py.convert',convert)
    names=[f'openarm_right_joint{i}' for i in range(1,8)];node=Mock();callback=[]
    node.create_subscription.side_effect=lambda typ,topic,fn,qos:callback.append(fn)
    manifest=tmp_path/'manifest.json';manifest.write_text(json.dumps({}))
    with patch('socket.socket'),patch('threading.Thread'):
        reader=PassiveRuntimeReader(node,S(joint_names=names),manifest,root=Path(__file__).resolve().parents[1],bus='can0',read_timeout_s=4.)
        callback[0](S(name=['openarm_right_finger_joint1'],position=[.04]));assert reader.joints is None
        callback[0](S(name=names,position=[.1]*7));saved=reader.joints
        callback[0](S(name=['openarm_right_finger_joint1'],position=[.02]))
        assert reader.joints==saved and reader.joints['name']==names
        reader.close()
