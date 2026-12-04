"""Select metadata identity supplied by current session; no hardware I/O."""
import json
from pathlib import Path


def recording_driver(args, legacy_state):
    current = getattr(args, 'driver_pid', None)
    if current is not None:
        return int(current)
    return int(json.loads(Path(legacy_state).read_text())['driver_pid'])
