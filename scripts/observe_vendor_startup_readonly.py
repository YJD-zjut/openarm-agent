#!/usr/bin/env python3
"""Record startup state only. No action clients, command publishers or services."""

import json
from pathlib import Path
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState


def main():
    output = Path(__file__).resolve().parents[1] / 'logs/vendor_compat_startup_20261022_01.json'
    if output.exists():
        raise RuntimeError('Refusing to overwrite previous startup observation')
    rclpy.init()
    node = Node('observe_vendor_startup_readonly')
    samples = []
    start = time.monotonic()

    def callback(msg):
        samples.append({'elapsed': time.monotonic() - start,
                        'stamp_sec': msg.header.stamp.sec, 'stamp_nsec': msg.header.stamp.nanosec,
                        'names': list(msg.name), 'position': list(msg.position),
                        'velocity': list(msg.velocity), 'effort': list(msg.effort)})

    subscription = node.create_subscription(JointState, '/joint_states', callback, qos_profile_sensor_data)
    try:
        while time.monotonic() - start < 15.0:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        output.write_text(json.dumps({'samples': samples, 'duration_sec': time.monotonic() - start}, indent=2))
        node.destroy_subscription(subscription)
        node.destroy_node()
        rclpy.shutdown()
    summary = {'samples': len(samples), 'output': str(output), 'joint_span_rad': {}}
    for name in [f'openarm_{side}_joint{i}' for side in ['left', 'right'] for i in range(1, 8)]:
        values = [s['position'][s['names'].index(name)] for s in samples
                  if name in s['names'] and s['names'].index(name) < len(s['position'])]
        if values:
            summary['joint_span_rad'][name] = max(values) - min(values)
    print(json.dumps(summary, indent=2))
    return 0 if samples else 1


if __name__ == '__main__':
    raise SystemExit(main())
