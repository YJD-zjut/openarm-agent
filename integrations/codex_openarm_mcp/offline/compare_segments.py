"""Compare separate and batched CLIPSeg on the same archived frame."""
import json
import sys
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
import numpy as np
from scene_data import capture
from openarm_mcp.scene_engine import SceneEngine
from openarm_mcp.grasp_preview import CameraCalibration


def main(root):
    snap = capture(root/'live')
    engine = SceneEngine(SimpleNamespace(get=lambda _:snap),CameraCalibration())
    args = dict(snapshot_id=snap['snapshot_id'],camera='d415')
    queries = ['red block','white computer mouse','black laptop']
    def masks(group):
        out = np.zeros(engine.view(**args).valid.shape,bool)
        for row in group['measurements']:
            bits,shape = engine.records[row['measurement_id']][1:]
            out |= np.unpackbits(bits,count=out.size).reshape(shape).astype(bool)
        return out
    start = perf_counter()
    single = [engine.call('segment',description=q,**args) for q in queries]
    split = perf_counter()
    batch = engine.call('segment_many',descriptions=queries,**args)
    end = perf_counter()
    scores = {}
    for q,a,b in zip(queries,single,batch['groups'],strict=True):
        x,y = masks(a),masks(b)
        scores[q] = dict(counts=[len(a['measurements']),len(b['measurements'])],
                         union_iou=float((x&y).sum()/(x|y).sum()) if (x|y).any() else None)
    print(json.dumps(dict(source=batch['source'],separate_s=split-start,batch_s=end-split,
                          comparisons=scores),indent=2,allow_nan=False))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
