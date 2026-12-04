"""Synthetic RobotSnapshot used in the visual drill."""
from datetime import datetime, timezone
from time import time_ns
from openarm_agent.bridge import RobotSnapshot


def fixture_snapshot(camera):
    stamp = time_ns()
    return RobotSnapshot(
        str(stamp), datetime.fromtimestamp(stamp/1e9, timezone.utc),
        {'joint_state': {'stamp_ns': stamp, 'position': [0.]*7},
         'camera': {camera: {'received_unix_ns': stamp, 'camera_serial': f'synthetic-{camera}'}}},
        {camera: b'fixture'}, [], camera, {'frame_id': 'openarm_body_link0', 'synthetic': True},
    )
