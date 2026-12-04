#!/usr/bin/env python3
"""Review historical path suitability without importing ROS or commanding hardware."""
import argparse
import json
import math
from pathlib import Path


def review(plan):
    start = plan['command_start_rad']
    actual = plan['actual_start_rad']
    waypoints = plan['spatial_waypoints_rad']
    if len(start) != 7 or len(actual) != 7 or len(waypoints) < 2 or any(len(p) != 7 for p in waypoints):
        raise ValueError('Expected seven-joint states and at least two waypoints')
    if max(abs(a-b) for a, b in zip(start, waypoints[0])) > 1e-8:
        raise ValueError('First waypoint does not match command start')
    offset = [a-b for a, b in zip(start, actual)]
    changes = [waypoints[-1][j]-waypoints[0][j] for j in range(7)]
    return {
        'offline_only': True,
        'initial_reference_minus_actual_rad': offset,
        'initial_reference_minus_actual_deg': [math.degrees(v) for v in offset],
        'reference_motion_rad': changes,
        'reference_motion_deg': [math.degrees(v) for v in changes],
        'joint_excited_at_0p01rad_analysis_threshold': [abs(v) >= .01 for v in changes],
        'largest_waypoint_step_rad': max(abs(b-a) for left, right in zip(waypoints, waypoints[1:])
                                         for a, b in zip(left, right)),
        'repeat_without_fresh_state_allowed': False,
        'safe_to_execute': False,
        'reason': 'Historical state and model-only screening cannot establish a fresh continuous start, physical clearance, or verified stop/hold.'
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = review(json.loads(args.plan.read_text()))
    result['source_plan'] = str(args.plan)
    with args.output.open('x') as output:
        json.dump(result, output, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k not in ('initial_reference_minus_actual_rad', 'reference_motion_rad')}, indent=2))


if __name__ == '__main__':
    main()
