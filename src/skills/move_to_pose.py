"""Adapter from structured Agent goals to a local pose executor."""
import json
from pathlib import Path
import subprocess


def execute_pose_goal(goal, executor, *, previous, output, binary):
    output = Path(output)
    record = {'goal': goal, 'previous': str(previous)}
    try:
        result = executor(**goal, previous=previous, output=output, binary=binary)
    except (TimeoutError, subprocess.TimeoutExpired) as error:
        result = {'status': 'timeout', 'error': str(error)}
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        result = {'status': 'failed', 'error': str(error)}
    record['result'] = result
    output.mkdir(parents=True, exist_ok=True)
    (output / 'skill_result.json').write_text(json.dumps(record, indent=2) + '\n')
    return result
