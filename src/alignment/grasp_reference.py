"""Read-only teaching snapshots and checks for a local grasp reference."""
from __future__ import annotations

import math
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

from calibration.sample_timing import validate_state_window


JOINTS = [f'joint_{i}' for i in range(1, 8)]


def modeled_tcp(state, model_path):
    """Record FK as model-derived metadata, never as physical accuracy evidence."""
    def multiply(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

    def rotation(axis, angle):
        length = math.sqrt(sum(x*x for x in axis))
        if length == 0:
            raise ValueError('Invalid model joint axis')
        x, y, z = [v/length for v in axis]
        c, s, t = math.cos(angle), math.sin(angle), 1-math.cos(angle)
        return [[t*x*x+c, t*x*y-s*z, t*x*z+s*y, 0],
                [t*x*y+s*z, t*y*y+c, t*y*z-s*x, 0],
                [t*x*z-s*y, t*y*z+s*x, t*z*z+c, 0], [0,0,0,1]]

    def numbers(text):
        return [float(x) for x in text.split()]

    parents = {j.find('child').get('link'):j for j in ET.parse(model_path).getroot().findall('joint')}
    chain, link = [], 'openarm_right_hand_tcp'
    while link != 'openarm_body_link0':
        joint = parents[link]
        chain.append(joint)
        link = joint.find('parent').get('link')
    result = [[float(i == j) for j in range(4)] for i in range(4)]
    for joint in reversed(chain):
        origin = joint.find('origin')
        xyz = numbers(origin.get('xyz', '0 0 0')) if origin is not None else [0,0,0]
        rpy = numbers(origin.get('rpy', '0 0 0')) if origin is not None else [0,0,0]
        fixed = multiply(multiply(rotation([0,0,1], rpy[2]), rotation([0,1,0], rpy[1])), rotation([1,0,0], rpy[0]))
        for i in range(3):
            fixed[i][3] = xyz[i]
        result = multiply(result, fixed)
        if joint.get('type') in ('revolute', 'continuous'):
            key = joint.get('name').replace('openarm_right_joint', 'joint_')
            result = multiply(result, rotation(numbers(joint.find('axis').get('xyz')), state['joints_rad'][key]))
        elif joint.get('type') != 'fixed':
            raise ValueError('Unsupported joint type in stock arm chain')
    return {'matrix':result, 'base_frame':'openarm_body_link0',
            'ee_frame':'openarm_right_hand_tcp', 'source':'FK from measured joints',
            'model_path':str(model_path), 'physical_accuracy_verified':False}


def read_state(path: Path):
    with path.open() as handle:
        state = yaml.safe_load(handle)
        stat = os.fstat(handle.fileno())
    if not isinstance(state, dict):
        raise ValueError('Invalid joint state')
    # YAML may decode the writer's timestamp as a datetime; keep JSON artifacts portable.
    if state.get('recorded_at') is not None:
        state['recorded_at'] = str(state['recorded_at'])
    state['_snapshot'] = {'file_mtime_ns': stat.st_mtime_ns,
                          'file_mtime_s': stat.st_mtime,
                          'host_read_time_s': time.time()}
    gripper = state.get('gripper_rad')
    if not state.get('has_gripper') or gripper is None or not math.isfinite(gripper):
        raise ValueError('Missing actual gripper feedback')
    return state


def check_static(states, cfg):
    result = validate_state_window(states, JOINTS,
        max_age_s=cfg['max_state_age_s'],
        max_drift_rad=math.radians(cfg['max_capture_joint_range_deg']))
    grip_range = max(s['gripper_rad'] for s in states) - min(s['gripper_rad'] for s in states)
    if abs(math.degrees(grip_range)) > cfg['max_gripper_difference_deg']:
        raise ValueError('Gripper moved during capture')
    return result


def check_sequence(points):
    kinds = [p['kind'] for p in points]
    if not kinds or kinds[0] != 'observation':
        raise ValueError('Record the safe observation first')
    if len(kinds) < 3 or kinds[-1] != 'grasp_success' or 'descent' not in kinds[1:-1]:
        raise ValueError('Need descent waypoint(s), then an operator-confirmed successful grasp')
    if not points[-1].get('operator_confirmed_centered_stable_grasp'):
        raise ValueError('Successful centered grasp has not been confirmed')
    return points[0]


def check_restored(points, state, cfg):
    observation = check_sequence(points)
    reference = observation['state']
    if any(not math.isfinite(state['joints_rad'][k]) for k in JOINTS):
        raise ValueError('Invalid actual joint feedback')
    if not math.isfinite(state['gripper_rad']):
        raise ValueError('Invalid actual gripper feedback')
    maximum = max(abs(state['joints_rad'][k] - reference['joints_rad'][k]) for k in JOINTS)
    grip = abs(state['gripper_rad'] - reference['gripper_rad'])
    if math.degrees(maximum) > cfg['max_restore_joint_difference_deg']:
        raise ValueError('Actual joints do not match the taught observation configuration')
    if math.degrees(grip) > cfg['max_gripper_difference_deg']:
        raise ValueError('Actual gripper opening does not match the observation')
    return {'max_joint_difference_deg': math.degrees(maximum),
            'gripper_difference_deg': math.degrees(grip),
            'physical_pose_accuracy_verified': False}
