"""Independent ROS 3.10 subscriber. No publishers, services, actions or drivers."""
from collections import deque
import json
import math
import os
from pathlib import Path
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState

DESTINATION = Path('/dev/shm/openarm_mcp_joint_observations.json')
NAMES = [f'openarm_right_joint{i}' for i in range(1, 8)] + ['openarm_right_finger_joint1']


class Observer(Node):
    def __init__(self):
        super().__init__('openarm_mcp_readonly_joint_observer')
        self.rows = deque(maxlen=512)
        self.subscription = self.create_subscription(JointState, '/joint_states', self.receive,
                                                     qos_profile_sensor_data)
        self.timer = self.create_timer(.05, self.flush)

    def receive(self, message):
        if len(message.name) != len(message.position) or len(set(message.name)) != len(message.name):
            return
        values = dict(zip(message.name, message.position))
        if any(n not in values or not math.isfinite(values[n]) for n in NAMES):
            return
        stamp = message.header.stamp.sec * 1_000_000_000 + message.header.stamp.nanosec
        self.rows.append({'stamp_ns': stamp, 'received_unix_ns': time.time_ns(),
                          'positions': {n: values[n] for n in NAMES}})

    def flush(self):
        temporary = DESTINATION.with_suffix('.tmp')
        payload = json.dumps({'source': 'readonly_joint_states_subscription',
                              'writer_pid': os.getpid(), 'messages': list(self.rows)}, allow_nan=False)
        fd = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(payload)
        os.replace(temporary, DESTINATION)


def main():
    rclpy.init()
    node = Observer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
