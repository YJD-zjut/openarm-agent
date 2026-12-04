#!/usr/bin/env python3
"""Read current joints and screen a small side-lift candidate; no motion target."""
import copy
import argparse
import json
from pathlib import Path
import socket
import struct
import sys
import time

import numpy as np
import rclpy
from controller_manager_msgs.srv import ListHardwareComponents, SetHardwareComponentState
from moveit_msgs.msg import RobotState, PlanningSceneComponents
from moveit_msgs.srv import GetStateValidity, GetPlanningScene

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--j1-load-comparison', action='store_true')
    parser.add_argument('--no-camera-reset', action='store_true')
    parser.add_argument('--no-camera-j2', action='store_true')
    args = parser.parse_args()
    assert sum([args.j1_load_comparison, args.no_camera_reset, args.no_camera_j2]) <= 1
    axis = 0 if args.j1_load_comparison else 1
    prefix = 'vendor_j1_load_compare_review_' if args.j1_load_comparison else 'vendor_short_side_review_'
    if args.no_camera_reset:
        prefix = 'vendor_nocamera_reset_'
    elif args.no_camera_j2:
        prefix = 'vendor_nocamera_j2_review_'
    out = ROOT / ('logs/' + prefix + time.strftime('%Y%m%d_%H%M%S'))
    out.mkdir(exist_ok=False)
    rclpy.init()
    node = rclpy.create_node('vendor_short_side_plan_only')

    def call(kind, name, request=None):
        client = node.create_client(kind, name)
        assert client.wait_for_service(timeout_sec=10), name
        future = client.call_async(request or kind.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=10)
        assert future.done() and future.result() is not None, name
        return future.result()

    def transition(label):
        request = SetHardwareComponentState.Request()
        request.name = 'openarm_left_hardware_interface'
        request.target_state.label = label
        response = call(SetHardwareComponentState, '/controller_manager/set_hardware_component_state', request)
        assert response.ok and response.state.label == label

    sockets = {}
    baseline = {}
    command = {}
    left_inactive = False
    try:
        states = {x.name: x.state.label for x in call(ListHardwareComponents, '/controller_manager/list_hardware_components').component}
        assert states == {'openarm_right_hardware_interface': 'active', 'openarm_left_hardware_interface': 'unconfigured'}, states
        for side, interface in [('right', 'can0'), ('left', 'can1')]:
            bus = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
            bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
            bus.bind((interface,))
            bus.settimeout(.02)
            sockets[side] = bus
        # The tested startup guard blocks MIT writes while this component is inactive.
        transition('inactive')
        left_inactive = True
        end = time.monotonic() + .5
        while time.monotonic() < end:
            for side, bus in sockets.items():
                try:
                    packet = bus.recv(72)
                except socket.timeout:
                    continue
                can_id, length = struct.unpack_from('=IB', packet)
                data = packet[8:8 + length]
                if side == 'left' and 1 <= can_id <= 8:
                    raise RuntimeError('Unexpected left command while inactive')
                if 0x11 <= can_id <= 0x18 and length == 8:
                    baseline[(side, can_id)] = {'q': int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5,
                                                'received_monotonic': time.monotonic()}
                elif side == 'right' and 1 <= can_id <= 7 and length == 8 and data[:7] != b'\xff' * 7:
                    command[can_id] = int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5
        transition('unconfigured')
        left_inactive = False
        assert len(baseline) == 16, 'Incomplete dual-arm feedback'
        assert all(time.monotonic() - row['received_monotonic'] < 2 for row in baseline.values())
        state = RobotState()
        state.is_diff = False
        for side in ['left', 'right']:
            for i in range(1, 9):
                name = f'openarm_{side}_joint{i}' if i <= 7 else f'openarm_{side}_finger_joint1'
                q = baseline[(side, i + 16)]['q']
                state.joint_state.name.append(name)
                state.joint_state.position.append(q if i <= 7 else q * .044 / -1.0472)
        kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
        q0 = np.array([baseline[('right', i + 16)]['q'] for i in range(1, 8)])
        preserve = args.j1_load_comparison or args.no_camera_reset or args.no_camera_j2
        command_start = np.array([command[i] for i in range(1, 8)]) if preserve else q0.copy()
        goal = command_start.copy()
        goal[axis] += .08
        if args.no_camera_j2:
            original_review = json.loads((ROOT / 'logs/vendor_short_side_review_20261023_144344/plan_review.json').read_text())
            original_start = np.array(original_review['actual_start_rad'])
            assert max(abs(original_start-command_start)) <= .0004, 'Baseline reference not restored'
            command_start = original_start
            goal = np.array(original_review['goal_rad'])
        if args.no_camera_reset:
            original_review = json.loads((ROOT / 'logs/vendor_short_side_review_20261023_144344/plan_review.json').read_text())
            goal = np.array(original_review['actual_start_rad'])
            assert max(abs(goal-command_start)) <= .081
        assert kin.within_limits(q0, margin=.02) and kin.within_limits(goal, margin=.02)
        positions = []
        for index in range(81):
            request = GetStateValidity.Request()
            request.group_name = 'right_arm'
            request.robot_state = copy.deepcopy(state)
            values = command_start + (goal - command_start) * index / 80
            for name, value in zip(kin.joint_names, values):
                request.robot_state.joint_state.position[state.joint_state.name.index(name)] = float(value)
            response = call(GetStateValidity, '/check_state_validity', request)
            assert response.valid, [(c.contact_body_1, c.contact_body_2) for c in response.contacts]
            positions.append(values.tolist())
            if args.j1_load_comparison:
                # Also check the currently lagging J2 side of the actual-to-command envelope.
                request.robot_state.joint_state.position[state.joint_state.name.index(kin.joint_names[1])] = float(q0[1])
                response = call(GetStateValidity, '/check_state_validity', request)
                assert response.valid, [(c.contact_body_1, c.contact_body_2) for c in response.contacts]
            elif args.no_camera_reset or args.no_camera_j2:
                for name, value in zip(kin.joint_names, q0 + (goal-q0) * index/80):
                    request.robot_state.joint_state.position[state.joint_state.name.index(name)] = float(value)
                response = call(GetStateValidity, '/check_state_validity', request)
                assert response.valid, [(c.contact_body_1, c.contact_body_2) for c in response.contacts]
        scene_request = GetPlanningScene.Request()
        scene_request.components.components = PlanningSceneComponents.WORLD_OBJECT_GEOMETRY
        scene = call(GetPlanningScene, '/get_planning_scene', scene_request).scene
        points = []
        for i in range(61):
            s = i / 60
            blend = 10 * s**3 - 15 * s**4 + 6 * s**5
            points.append({'time_from_start_sec': i / 10, 'positions_rad': (command_start + (goal-command_start) * blend).tolist()})
        result = {'arm_side': 'right', 'plan_only': True, 'execution_authorized': False,
                  'joint_names': kin.joint_names, 'points': points,
                  'actual_start_rad': q0.tolist(), 'goal_rad': goal.tolist(),
                  'command_start_rad': command_start.tolist(), 'moving_joint_index': axis,
                  'baseline_restore_only': args.no_camera_reset,
                  'no_camera_j2_repeat': args.no_camera_j2,
                  'joint_delta_rad': (goal-command_start).tolist(), 'duration_sec': 6,
                  'max_joint_velocity_rad_s': .025, 'checked_model_samples': len(positions),
                  'collision_free_in_current_model': True,
                  'world_object_ids': [o.id for o in scene.world.collision_objects],
                  'd435_collision_geometry_present': False,
                  'model_tcp_start_m': kin.forward(q0)[:3,3].tolist(),
                  'model_tcp_goal_m': kin.forward(goal)[:3,3].tolist(),
                  'full_joint_snapshot': dict(zip(state.joint_state.name, state.joint_state.position)),
                  'coordinate_semantics': 'Absolute references restored smoothly to the recorded baseline, without stopping the driver.' if args.no_camera_reset else ('Absolute targets; nonmoving command references retained to avoid unloading the existing hold.' if args.j1_load_comparison else 'Absolute joint positions from actual snapshot; J2 changes only.'),
                  'no_motor_enable_or_target_sent_by_this_script': True}
        (out / 'plan_review.json').write_text(json.dumps(result, indent=2))
        if args.no_camera_j2:
            original_payload = ROOT / 'logs/vendor_short_side_review_20261023_144344/vendor_playback_review.json'
            normalized = json.loads(original_payload.read_text())['trajectory']
            assert all(np.max(np.abs(np.array(a['positions_rad'])-b['right_arm'])) < 1e-12 and a['time_from_start_sec']==b['time'] for a,b in zip(points, normalized))
            (out / 'vendor_playback_review.json').write_bytes(original_payload.read_bytes())
        print(json.dumps({k:v for k,v in result.items() if k != 'points'}, indent=2))
        print(str(out / 'plan_review.json'))
    finally:
        if left_inactive:
            transition('unconfigured')
        for bus in sockets.values():
            bus.close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
