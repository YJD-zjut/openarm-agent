"""Evaluate recorded RGB-D samples only. Use the V3 report directory as input."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from time import perf_counter
from scene_data import capture, replay
from openarm_mcp.scene_engine import SceneEngine
from openarm_mcp.grasp_preview import CameraCalibration


def main(root):
    static = capture(root/'live')
    old = replay('57dc8a0f6dd244f59c35898209c4842b')
    samples = {s['snapshot_id']:s for s in (static,old)}
    engine = SceneEngine(SimpleNamespace(get=samples.__getitem__),CameraCalibration())
    for sample,cam,query in [(old,'d415','red block'),(old,'d435','red block'),
                             (static,'d415','red block'),(static,'d415','white computer mouse'),
                             (static,'d415','black laptop')]:
        start = perf_counter()
        seg = engine.call('segment',snapshot_id=sample['snapshot_id'],camera=cam,description=query)
        elapsed = perf_counter()-start
        results = []
        for row in seg['measurements']:
            start = perf_counter()
            out = engine.call('grasp_geometry',measurement_id=row['measurement_id'])
            assert not out['execution_authorized'] and not out['planning_authority']
            results.append(dict(row=row,preview=out,geometry_s=perf_counter()-start))
        print(json.dumps(dict(segment_s=elapsed,source=seg['source'],segmentation=seg['segmentation'],
                              results=results),allow_nan=False),flush=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
