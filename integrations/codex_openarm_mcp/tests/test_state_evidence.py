import json
from unittest.mock import patch

import numpy as np
import pytest

from openarm_mcp.state_evidence import StateEvidence


class Model:
    joint_names = [f'j{i}' for i in range(7)]
    base_link = 'base'
    tip_link = 'tcp'
    def forward(self, q):
        assert q == list(range(7))
        return np.eye(4)


def fixture_frame(source='robot_bridge'):
    return {'source': source, 'revision': 'r1', 'freshness': 'unknown',
            'components': {'joint_state': {'name': list(reversed(Model.joint_names)),
            'position': list(reversed(range(7))), 'stamp_ns': 123}}}


def write_cache(path, stamp=123, value=.002):
    positions = dict(zip(Model.joint_names, range(7)))
    positions['openarm_right_finger_joint1'] = value
    path.write_text(json.dumps({'source': 'readonly_joint_states_subscription', 'messages': [
        {'stamp_ns': stamp, 'positions': positions, 'received_unix_ns': 456}]}))


def test_exact_message_binding_and_fk(tmp_path):
    cache = tmp_path/'cache'; write_cache(cache)
    frame = fixture_frame()
    with patch('openarm_mcp.state_evidence.CACHE', cache):
        StateEvidence(Model()).enrich(frame)
    result = frame['robot_evidence']
    assert not result['errors']
    assert result['tcp_pose']['source'] == 'encoder_FK_from_snapshot_joint_state'
    assert result['gripper']['positions'] == [.002]
    assert result['gripper']['revision'] == 'r1'
    assert not result['absolute_accuracy_verified']


@pytest.mark.parametrize('stamp,source,expected', [
    (124, 'robot_bridge', 'exact_ros_message_not_in_gripper_cache'),
    (123, 'replay', 'live_gripper_cache_not_used_for_nonlive_observation')])
def test_no_nearest_message_or_replay_substitution(tmp_path, stamp, source, expected):
    cache = tmp_path/'cache'; write_cache(cache, stamp)
    frame = fixture_frame(source)
    with patch('openarm_mcp.state_evidence.CACHE', cache):
        StateEvidence(Model()).enrich(frame)
    assert frame['robot_evidence']['gripper'] is None
    assert expected in frame['robot_evidence']['errors']


@pytest.mark.parametrize('mode', ['missing', 'oversize', 'invalid_json', 'wrong_positions', 'duplicate_stamp'])
def test_bad_cache_does_not_fake_gripper(tmp_path, mode):
    cache = tmp_path/'cache'
    if mode == 'oversize': cache.write_bytes(b' ' * (1024*1024+1))
    elif mode == 'invalid_json': cache.write_text('!')
    elif mode != 'missing':
        write_cache(cache)
        data = json.loads(cache.read_text())
        if mode == 'wrong_positions': data['messages'][0]['positions']['j1'] = 42
        else: data['messages'] *= 2
        cache.write_text(json.dumps(data))
    frame = fixture_frame()
    with patch('openarm_mcp.state_evidence.CACHE', cache): StateEvidence(Model()).enrich(frame)
    assert frame['robot_evidence']['gripper'] is None
    assert frame['robot_evidence']['tcp_pose'] is not None
    assert frame['robot_evidence']['errors']
