"""Publish measured right-arm positions from state queries on a separate ROS topic."""
import subprocess
import time

import rclpy
from sensor_msgs.msg import JointState

from check_can_motor_feedback import capture_feedback


def main():
    rclpy.init()
    node = rclpy.create_node('readonly_right_joint_publisher')
    publisher = node.create_publisher(JointState, '/openarm_observation/joint_states', 10)
    names = [f'openarm_right_joint{index}' for index in range(1, 8)]
    try:
        while rclpy.ok():
            teaching = subprocess.run(['pgrep', '-x', 'gravity_comp'], capture_output=True)
            if teaching.returncode != 1:
                raise SystemExit('Direct state queries require the teaching process to be stopped')
            snapshot = capture_feedback(interfaces=('can0',), rounds=1, verbose=False)
            msg = JointState()
            msg.header.stamp = node.get_clock().now().to_msg()
            msg.name = names
            msg.position = snapshot['buses']['can0']['joints_rad']
            publisher.publish(msg)
            time.sleep(.05)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
