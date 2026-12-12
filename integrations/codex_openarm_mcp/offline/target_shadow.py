"""Export a shadow proposal from a specific replay result. No planning imports."""
import json
from pathlib import Path
from types import SimpleNamespace
import sys
from scene_data import replay
from openarm_mcp.scene_engine import SceneEngine
from openarm_mcp.grasp_preview import CameraCalibration


def export(entry):
    source = entry['source']
    sample = replay(source['snapshot_id'])
    engine = SceneEngine(SimpleNamespace(get=lambda _:sample),CameraCalibration())
    group = engine.call('segment',snapshot_id=source['snapshot_id'],camera=source['camera'],
                        description=entry['segmentation']['description'],
                        threshold=entry['segmentation']['threshold'])
    if len(group['measurements'])!=1 or len(entry['results'])!=1:
        raise ValueError('ambiguous_replay')
    uid = group['measurements'][0]['measurement_id']
    if uid!=entry['results'][0]['preview']['measurement_id']:
        raise ValueError('replay_measurement_mismatch')
    return engine.call('collision',measurement_id=uid,extend_to_support=True,include_voxels=True)


if __name__=='__main__':
    lines = Path(sys.argv[1]).read_text().splitlines()
    print(json.dumps(export(json.loads(lines[int(sys.argv[2])])),allow_nan=False,indent=2))
