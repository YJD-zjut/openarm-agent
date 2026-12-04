#!/usr/bin/env python3
"""Freeze a reviewed historical air path as data; never connect to a robot."""
import argparse
import hashlib
import json
from pathlib import Path

from review_fixed_path_offline import review


def freeze(plan, plan_bytes):
    assessment = review(plan)
    return {
        'schema': 'offline_fixed_baseline_candidate_v1',
        'offline_only': True,
        'execution_allowed': False,
        'plan_sha256': hashlib.sha256(plan_bytes).hexdigest(),
        'frame': plan['frame'],
        'start_reference_rad': plan['command_start_rad'],
        'historical_actual_start_rad': plan['actual_start_rad'],
        'waypoints_rad': plan['spatial_waypoints_rad'],
        'outbound_duration_sec': plan['segments'][0]['duration_sec'],
        'separate_return_required': True,
        'planned_motion_xyz_mm': plan['command_delta_mm'],
        'historical_start_gap_deg': assessment['initial_reference_minus_actual_deg'],
        'excited_at_analysis_threshold': assessment['joint_excited_at_0p01rad_analysis_threshold'],
        'unresolved': [
            'Current reference/actual start must be freshly measured and stable; never reset support to historical state.',
            'Current physical obstacles, payload, and gripper geometry require a new path screen.',
            'A monitored hold/stop and abnormal-exit procedure must be reviewed before motion.',
            'The historical reference has nonzero Z change; this is not a pure horizontal reference.'
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    data = args.plan.read_bytes()
    candidate = freeze(json.loads(data), data)
    with args.output.open('x') as output:
        json.dump(candidate, output, indent=2)
    print(f"Frozen offline candidate: {args.output}; executable: false")


if __name__ == '__main__':
    main()
