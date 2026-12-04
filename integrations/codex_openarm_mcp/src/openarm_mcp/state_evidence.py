"""Snapshot-bound FK and exact-message gripper evidence; no ROS or network I/O."""
import json
import math
from pathlib import Path

CACHE = Path('/dev/shm/openarm_mcp_joint_observations.json')
LIMIT = 1024 * 1024


class StateEvidence:
    def __init__(self, model, calibration=None):
        self.model = model
        self.calibration = calibration

    def enrich(self, frame):
        state = frame.get('components', {}).get('joint_state')
        if not state:
            return
        names = state.get('name', [])
        positions = state.get('position', [])
        result = {'tcp_pose': None, 'gripper': None, 'errors': [],
                  'external_measurement': False, 'absolute_accuracy_verified': False}
        frame['robot_evidence'] = result
        if self.calibration is not None:
            frame['calibration_reference'] = self.calibration(frame)
        try:
            if len(set(names)) != len(names) or len(names) != len(positions):
                raise ValueError('invalid names')
            by_name = dict(zip(names, positions))
            q = [by_name[n] for n in self.model.joint_names]
            if not all(type(v) in (int, float) and math.isfinite(v) for v in q):
                raise ValueError('invalid positions')
            result['tcp_pose'] = {'T_base_tcp': self.model.forward(q).tolist(),
                'base_frame': self.model.base_link, 'tcp_frame': self.model.tip_link,
                'source': 'encoder_FK_from_snapshot_joint_state',
                'ros_stamp_ns': state['stamp_ns'], 'revision': frame['revision'],
                'external_measurement': False, 'absolute_accuracy_verified': False}
        except (KeyError, ValueError, TypeError):
            result['errors'].append('snapshot_joint_state_invalid_for_fk')
            return
        if frame.get('source') != 'robot_bridge':
            result['errors'].append('live_gripper_cache_not_used_for_nonlive_observation')
            return
        try:
            if CACHE.is_symlink():
                raise ValueError('symlink')
            with CACHE.open('rb') as stream:
                raw = stream.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError('size')
            data = json.loads(raw)
            if data.get('source') != 'readonly_joint_states_subscription':
                raise ValueError('source')
            rows = data['messages']
            if type(rows) is not list or len(rows) > 512:
                raise ValueError('rows')
            matches = [r for r in rows if r.get('stamp_ns') == state['stamp_ns']]
            if len(matches) != 1:
                result['errors'].append('exact_ros_message_not_in_gripper_cache')
                return
            row = matches[0]
            if any(row['positions'].get(n) != by_name[n] for n in self.model.joint_names):
                raise ValueError('positions')
            value = row['positions'].get('openarm_right_finger_joint1')
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError('finger')
            result['gripper'] = {'source': data['source'], 'source_topic': '/joint_states',
                'joint_names': ['openarm_right_finger_joint1'], 'positions': [value],
                'position_unit': 'm', 'ros_stamp_ns': row['stamp_ns'],
                'received_unix_ns': row['received_unix_ns'], 'revision': frame['revision'],
                'pairing': 'exact_ros_stamp_and_seven_positions', 'verified': False,
                'freshness': frame.get('freshness', 'unknown'),
                'interpretation': 'Measured finger slide; not jaw gap or force.'}
        except FileNotFoundError:
            result['errors'].append('readonly_gripper_cache_unavailable')
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            result['errors'].append('readonly_gripper_cache_invalid')
