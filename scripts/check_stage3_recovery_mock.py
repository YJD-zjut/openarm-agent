#!/usr/bin/env python3
"""Exercise recovered config and the retained Stage 3 sender on GenericSystem only."""
import copy
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
import yaml

os.environ.update(ROS_DOMAIN_ID='176', ROS_LOCALHOST_ONLY='1')
import rclpy
from controller_manager_msgs.srv import ListHardwareComponents, ListControllers
from sensor_msgs.msg import JointState

ROOT = Path(__file__).resolve().parents[1]


def main():
    staging = ROOT / 'generated/stage3_recovery_20261023/staging'
    config = yaml.safe_load((staging / 'real_unconfigured.yaml').read_text())
    tree = ET.fromstring(config['controller_manager']['ros__parameters']['robot_description'])
    for hardware in tree.findall('ros2_control/hardware'):
        hardware.clear()
        ET.SubElement(hardware, 'plugin').text = 'mock_components/GenericSystem'
    assert all(p.text == 'mock_components/GenericSystem' for p in tree.findall('ros2_control/hardware/plugin'))
    config['controller_manager']['ros__parameters']['robot_description'] = ET.tostring(tree, encoding='unicode')
    goal_data = yaml.safe_load((ROOT / 'generated/stage3_recovery_20261023/evidence/july_project_copy/config/teaching_points.yaml').read_text())
    ready = goal_data['teaching_points']['points']['ready']['joints_rad']
    goal = [ready[f'joint_{i}'] for i in range(1, 8)]
    result = {'simulation_only': True, 'ros_domain': 176, 'real_hardware_started': False}
    with tempfile.TemporaryDirectory() as temp, (staging / 'mock_integration.log').open('x') as log:
        path = Path(temp) / 'mock.yaml'
        path.write_text(yaml.safe_dump(config))
        manager = subprocess.Popen(['/opt/ros/humble/lib/controller_manager/ros2_control_node',
                                   '--ros-args', '--params-file', str(path)], stdout=log, stderr=subprocess.STDOUT)
        rclpy.init()
        node = rclpy.create_node('stage3_mock_integration')
        latest = {}
        def state(msg):
            latest.update(zip(msg.name, msg.position))
        node.create_subscription(JointState, '/joint_states', state, 10)
        def read(kind, service):
            client = node.create_client(kind, '/controller_manager/'+service)
            assert client.wait_for_service(timeout_sec=10)
            future = client.call_async(kind.Request())
            rclpy.spin_until_future_complete(node, future, timeout_sec=5)
            assert future.done() and future.result() is not None
            return future.result()
        def run(command):
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=20, check=True)
        try:
            hw = read(ListHardwareComponents, 'list_hardware_components').component
            assert len(hw)==2 and all(c.state.label=='unconfigured' and c.class_type=='mock_components/GenericSystem' for c in hw)
            assert not read(ListControllers, 'list_controllers').controller
            result['initial_components'] = {c.name:c.state.label for c in hw}
            run(['ros2','control','set_hardware_component_state','openarm_right_hardware_interface','active'])
            for controller in ['joint_state_broadcaster','right_forward_position_controller']:
                run(['ros2','run','controller_manager','spawner',controller])
            started = time.monotonic()
            run(['/usr/bin/python3',str(ROOT/'generated/stage3_recovery_20261023/evidence/send_joint_target_retained.py'),
                 '--arm-side','right','--joints',*[str(x) for x in goal],
                 '--publish-hz','50','--move-duration','3','--settle-time','1'])
            result['sender_process_duration_sec'] = time.monotonic()-started
            end = time.monotonic()+2
            while time.monotonic()<end:
                rclpy.spin_once(node, timeout_sec=.05)
            actual = [latest[f'openarm_right_joint{i}'] for i in range(1,8)]
            assert max(abs(a-b) for a,b in zip(actual,goal))<1e-9
            result.update(mock_goal_rad=goal, mock_actual_rad=actual,
                          sender_topic_and_config_integration_passed=True,
                          limitation='Ideal mock tracking validates interfaces only, not motor support, motion accuracy or stopping.')
        finally:
            node.destroy_node()
            rclpy.shutdown()
            manager.send_signal(signal.SIGINT)
            try:
                manager.wait(timeout=5)
            except subprocess.TimeoutExpired:
                manager.kill()
                manager.wait()
    (staging / 'mock_validation.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
