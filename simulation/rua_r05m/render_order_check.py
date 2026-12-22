"""Diagnose RGB equality using original pose and camera history; no physics stepping."""
from pathlib import Path
import json
import os
import sys
from model import make,mj,K
from vision import capture
import numpy as np


def main(p):
    out=Path(os.environ["R04_OUTPUT"])
    cfg=json.loads((p/"config.json").read_bytes())
    rows=list(map(json.loads,(p/"stream.jsonl").read_text().splitlines()))
    records=[r for r in rows if r["time_s"]<1.21]
    with np.load(p/"physics.npz",allow_pickle=False) as data:
        states={t:(q,v,u)for t,q,v,u in zip(data["time"],data["qpos"],data["qvel"],data["ctrl"])}
    result={}
    for kind in ("fresh","repeat","both_cameras","capture_order"):
        m=make(cfg)
        d=mj.MjData(m)
        views=mj.Renderer(m,height=480,width=640)
        def load(t):
            d.qpos[:],d.qvel[:],d.ctrl[:]=states[t]
            d.time=t
            mj.mj_forward(m,d)
        try:
            load(records[-2]["time_s"])
            if kind=="capture_order":
                load(records[0]["time_s"])
                for camera in K:capture(m,d,views,camera)
                views.enable_segmentation_rendering()
                for camera in K:
                    views.update_scene(d,camera=camera)
                    views.render()
                views.disable_segmentation_rendering()
                for r in records[:-2]:
                    load(r["time_s"])
                    capture(m,d,views,r["camera"])
            elif kind in ("repeat","both_cameras"):
                capture(m,d,views,"d415")
                if kind=="both_cameras":capture(m,d,views,"d435")
            last=[]
            for r in records[-2:]:
                load(r["time_s"])
                with np.load(p/"stream"/r["file"],allow_pickle=False) as a:
                    rgb,z,T=capture(m,d,views,r["camera"])
                    distance=np.abs(rgb.astype(int)-a["rgb"])
                    y,x=np.where(distance.max(axis=2)>0)
                    last.append(dict(camera=r["camera"],n=len(x),n_channels=int(np.count_nonzero(distance)),
                        max_rgb_delta=int(distance.max()),mean_abs=float(distance.mean()),
                        box_xyxy=[int(x.min()),int(y.min()),int(x.max()),int(y.max())] if len(x) else None,
                        z_identical=np.array_equal(z,a["z"]),pose_identical=np.array_equal(T,a["T"])))
            result[kind]=last
            print(kind,[(r["camera"],r["n_channels"],r["max_rgb_delta"])for r in last],flush=True)
        finally:
            views.close()
    (out/"audit.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    main(Path(sys.argv[1]))
