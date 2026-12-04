#!/usr/bin/env python3
"""Use the retained Stage 3 publisher for a reviewed reference-continuous ready path."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import rclpy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert hashlib.sha256(args.plan.read_bytes()).hexdigest() == args.sha256
    plan = json.loads(args.plan.read_text())
    historical = json.loads((root / 'logs/stage3_ready_segment_20261023_155520/plan_review.json').read_text())
    assert plan['goal_rad'] == historical['historical_ready_rad']
    assert plan['model_collision_free'] and plan['duration_sec'] == 12
    points = plan['points']
    assert len(points)==601 and points[0]['time_sec']==0 and points[-1]['time_sec']==12
    assert points[0]['positions_rad']==plan['command_start_rad']
    assert max(abs(a-b) for a,b in zip(points[-1]['positions_rad'],plan['goal_rad']))<1e-12
    for a,b in zip(points,points[1:]):
        assert 0 < b['time_sec']-a['time_sec'] < .021
        assert max(abs(x-y) for x,y in zip(a['positions_rad'],b['positions_rad'])) < .004
    sender_path = root / 'generated/stage3_recovery_20261023/evidence/send_joint_target_retained.py'
    audit = json.loads((root / 'generated/stage3_recovery_20261023/AUDIT.json').read_text())
    assert hashlib.sha256(sender_path.read_bytes()).hexdigest()==audit['sender_retained_sha256']
    spec = importlib.util.spec_from_file_location('retained_stage3_sender', sender_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rclpy.init()
    node = module.JointTargetSender('right',plan['goal_rad'],50,12,12)
    try:
        actual = node._wait_for_current_joints()
        assert max(abs(a-b) for a,b in zip(actual,plan['actual_start_rad']))<.003
        assert node.count_publishers('/right_forward_position_controller/commands')==1, 'Another command publisher exists'
        # Only the initial reference changes; the final task target is never offset.
        for current,next_point in zip(points,points[1:]):
            if not rclpy.ok():
                return
            node._publish_target(current['positions_rad'],next_point['time_sec']-current['time_sec'])
        node._publish_target(plan['goal_rad'],plan['settle_observation_sec'])
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__=='__main__':
    main()
