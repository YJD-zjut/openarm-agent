#!/usr/bin/env python3
"""Load the vendor controller configuration against mock hardware only."""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import yaml


def main():
    root = Path(__file__).resolve().parents[1]
    vendor = root / 'generated/vendor_new_source_20261022/install/openarm_bringup/share/openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml'
    joints = ''.join(f'<joint name="openarm_right_joint{i}"><command_interface name="position"/><state_interface name="position"/></joint>' for i in range(1, 8))
    urdf = '<robot name="offline"><ros2_control name="MockRight" type="system"><hardware><plugin>mock_components/GenericSystem</plugin></hardware>' + joints + '</ros2_control></robot>'
    env = dict(os.environ, ROS_DOMAIN_ID='173', ROS_LOCALHOST_ONLY='1')
    with tempfile.TemporaryDirectory(prefix='openarm_mock_') as temp:
        config = Path(temp) / 'mock.yaml'
        config.write_text(yaml.safe_dump({'controller_manager': {'ros__parameters': {
            'robot_description': urdf,
            'hardware_components_initial_state': {'unconfigured': ['MockRight']}}}}))
        with (root / 'generated/vendor_review_20261023/mock_manager.log').open('x') as log:
            process = subprocess.Popen(['/opt/ros/humble/lib/controller_manager/ros2_control_node',
                '--ros-args', '--params-file', str(vendor), '--params-file', str(config)],
                env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                # This process is isolated by domain and contains only GenericSystem.
                os.environ.update(ROS_DOMAIN_ID='173', ROS_LOCALHOST_ONLY='1')
                import rclpy
                from controller_manager_msgs.srv import ListHardwareComponents
                rclpy.init()
                node = rclpy.create_node('vendor_mock_check')
                client = node.create_client(ListHardwareComponents, '/controller_manager/list_hardware_components')
                if not client.wait_for_service(timeout_sec=15):
                    raise RuntimeError('Mock manager unavailable')
                future = client.call_async(ListHardwareComponents.Request())
                rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                response = future.result()
                assert response is not None and len(response.component) == 1
                hardware = response.component[0]
                assert hardware.class_type == 'mock_components/GenericSystem'
                assert hardware.state.label == 'unconfigured'
                results = {'initial_state': hardware.state.label, 'plugin': hardware.class_type}
                for command in [
                    ['ros2', 'control', 'set_hardware_component_state', 'MockRight', 'active'],
                    ['ros2', 'run', 'controller_manager', 'spawner', 'right_forward_position_controller'],
                    ['ros2', 'control', 'list_controllers']]:
                    result = subprocess.run(command, env=env, text=True, capture_output=True, timeout=20, check=True)
                    results[' '.join(command)] = result.stdout
                assert 'active' in result.stdout and 'right_forward_position_controller' in result.stdout
                node.destroy_node()
                rclpy.shutdown()
                (root / 'generated/vendor_review_20261023/mock_result.json').write_text(json.dumps(results, indent=2))
                print(json.dumps(results, indent=2))
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGINT)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()


if __name__ == '__main__':
    main()
