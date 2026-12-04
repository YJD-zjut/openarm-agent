"""Checks for a static calibration image bracketed by fresh joint snapshots."""
from __future__ import annotations

import math


def validate_state_window(snapshots, joint_names, *, max_age_s, max_drift_rad):
    if len(snapshots) < 2 or not joint_names:
        raise ValueError('Need joint snapshots before and after capture')
    updates, values, ages = set(), [], []
    for state in snapshots:
        timing = state.get('_snapshot', {})
        mtime = timing.get('file_mtime_s')
        received = timing.get('host_read_time_s')
        if mtime is None or received is None or not math.isfinite(mtime) or not math.isfinite(received):
            raise ValueError('Joint snapshot has no valid host timing')
        age = received - mtime
        if age < -0.01 or age > max_age_s:
            raise ValueError(f'Joint state is stale or clock changed (age {age:.3f}s)')
        updates.add(timing['file_mtime_ns'])
        row = []
        for name in joint_names:
            value = state.get('joints_rad', {}).get(name)
            if value is None or not math.isfinite(value):
                raise ValueError(f'Missing or invalid joint {name}')
            row.append(value)
        values.append(row)
        ages.append(age)
    if len(updates) < 2:
        raise ValueError('Joint state file did not update during capture')
    drift = max(max(row[i] for row in values) - min(row[i] for row in values)
                for i in range(len(joint_names)))
    if drift > max_drift_rad:
        raise ValueError(f'Arm moved during capture (joint range {math.degrees(drift):.3f} deg)')
    return {'max_joint_range_deg': math.degrees(drift), 'max_state_age_s': max(ages),
            'state_update_count': len(updates), 'snapshot_count': len(snapshots)}
