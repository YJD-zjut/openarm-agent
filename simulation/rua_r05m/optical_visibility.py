"""OFFLINE EVALUATION ONLY. No integration, planner, policy or model inputs.

Recover geometry-buffer masks from exact recorded states, contingent on
bit-identical RGB, measured depth and extrinsic reproduction. An occluder is
not assumed merely because a detector abstains.
"""
import hashlib
import json
from pathlib import Path
import os
import sys
import time

import numpy as np
from model import make, mj
from vision import capture


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def visibility(p,source,output):
    tic=time.monotonic()
    original=read(p/"config.json")
    m=make(original)
    d=mj.MjData(m)
    with np.load(p/"physics.npz",allow_pickle=False) as saved:
        times,qpos,qvel,ctrl=(saved[k] for k in ("time","qpos","qvel","ctrl"))
    fixture=[json.loads(x) for x in (p/"fixture.jsonl").read_text().splitlines()]
    intervention=read(p/"intervention.json")
    geo=m.geom(intervention["geom"])
    source_rgba=geo.rgba.copy()
    ids=[m.geom("block1").id,m.geom("block0").id]
    assert [original["objects"][k][3] for k in (1,0)]==["blue","yellow"]
    assert np.array_equal(source_rgba,fixture[0]["before"])
    masks=[]
    evidence=[]
    renderer=mj.Renderer(m,height=480,width=640)
    try:
        for r in source["pixels"]:
            t=r["sim_s"]
            i,=np.flatnonzero(abs(times-t)<1e-9)
            assert t==times[i]
            d.qpos[:],d.qvel[:],d.ctrl[:]=qpos[i],qvel[i],ctrl[i]
            d.time=t
            geo.rgba[:]=source_rgba
            # Compare the actual recorded transitions, never assume a color from the label.
            for f in fixture:
                if f["t"]<t:geo.rgba[:]=f["after"]
            mj.mj_forward(m,d)
            cam=r["camera"]
            stem=r["snapshot_id"]+cam
            path=p/"stream"/(stem+".npz")
            assert "sha256:"+digest(path.read_bytes())==r["archive_sha"]
            with np.load(path,allow_pickle=False) as packet:
                rgb,z,T=capture(m,d,renderer,cam)
                same_rgb=np.array_equal(rgb,packet["rgb"])
                same_depth=np.array_equal(z,packet["z"])
                same_pose=np.array_equal(T,packet["T"])
                body=json.loads(str(packet["body"]))
                assert body["state_id"]==r["snapshot_id"] and body["time_s"]==t
                assert np.array_equal(body["joints"],qpos[i,:18])
                err=dict(rgb_different_channels=int(np.count_nonzero(rgb!=packet["rgb"])),
                         max_depth_difference_m=float(np.max(np.abs(z-packet["z"]))),
                         max_transform_difference=float(np.max(np.abs(T-packet["T"]))))
            if not (same_rgb and same_depth and same_pose):
                raise ValueError(dict(reason="snapshot reconstruction mismatch",run=p.name,cam=cam,t=t,**err))
            renderer.enable_segmentation_rendering()
            try:
                renderer.update_scene(d,camera=cam)
                buffer=renderer.render()
            finally:renderer.disable_segmentation_rendering()
            geom=buffer[:,:,1]==mj.mjtObj.mjOBJ_GEOM
            pair=np.stack([geom&(buffer[:,:,0]==x) for x in ids])
            assert not (pair[0]&pair[1]).any()
            proj=r["anchor_projections"][0]
            pixel=proj.get("pixel")
            owner=target_at_pixel=None
            if pixel is not None:
                x,y=pixel
                target_at_pixel=bool(pair[0,y,x])
                if geom[y,x]:
                    j=int(buffer[y,x,0])
                    owner=dict(geom=j,name=m.geom(j).name,body=m.body(int(m.geom_bodyid[j])).name)
            evidence.append(dict(time_s=t,camera=cam,revision=r["revision"],snapshot=r["snapshot_id"],
                 png_sha=r["image_sha256"],rgb_sha=digest(rgb.tobytes()),state_index=int(i),
                 reconstruction=err,initial_blue_pixels=int(pair[0].sum()),initial_yellow_pixels=int(pair[1].sum()),
                 actual_highest_channel=[int(np.argmax(m.geom(x).rgba[:3])) for x in ids],
                 actual_rgba=[m.geom(x).rgba.tolist() for x in ids],changed=not np.array_equal(geo.rgba,source_rgba),
                 affected_geom=intervention["geom"],anchor=proj,anchor_is_initial_blue=target_at_pixel,
                 anchor_surface=owner))
            masks.append(np.packbits(pair,axis=-1))
    finally:
        renderer.close()
    target=output/(p.name+".npz")
    np.savez_compressed(target,masks=masks)
    return dict(run=p.name,condition=intervention["condition"],masks_sha256=digest(target.read_bytes()),
                mask_order=["block1","block0"],frame_count=len(evidence),records=evidence,
                physics_sha256=digest((p/"physics.npz").read_bytes()),wall_s=time.monotonic()-tic)


def main(review):
    out=Path(os.environ["R04_OUTPUT"])
    root=Path(review)
    assert (root/"exit").read_text().split()[-1]=="0"
    result=dict(runs={},policy_calls=0,integrations=0,renderer=mj.__version__,
                boundary="Offline geometry buffers only for pre-existing RGB-D with identical reconstructed frames, depth and camera poses. Edge pixels need not equal mixed RGB; no VLM receipt, general visibility, or actual recognition guarantee.")
    for key in sorted(x for x in root.iterdir() if x.is_dir() and x.name.startswith("M04-D")):
        data=read(key/"audit.json")
        row=visibility(Path("runs")/data["run"],data,out)
        result["runs"][key.name]=row
        print(key.name,row["run"],row["frame_count"],"aligned RGB-D",round(row["wall_s"],2),flush=True)
        (out/"audit.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    main(sys.argv[1])
