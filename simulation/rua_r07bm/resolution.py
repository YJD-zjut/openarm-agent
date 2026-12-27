"""Offline consequences of numerical differences on measured decisions.

Use only the previously recorded reception, simulation and model evidence.
No sensor trigger, model call, dispatch, score or threshold change.
"""
from base64 import b64decode
from io import BytesIO
import json
import math
from pathlib import Path

import numpy as np

from rua_r07m.phase import inspect
from .cross import B, OUT, save
from .effects import read, lines, sha


def panda(tag):
    prev=read(OUT.parent/"I01-R07BX1"/(tag+".json"))
    phase=inspect(B/tag)
    assert phase["run"]==prev["run"] and phase["subset"]==prev["archive"]["subset_sha256"]
    points=[]
    for q in prev["surfaces"]:
        # Translation-only sensitivity diagnostic. Do not infer pad rotation,
        # camera exposure time or actuation error from an equal TCP value.
        z=q["point"][2]*1e3
        lo=q["bounds"][0]*1e3
        dz=q["site_minus_eef_mm"][2]
        points.append(dict(request=q["request"],step=q["step"],camera=q["query"]["camera"],
            measured_margin_mm=z-lo, hand_site_minus_packet_mm=dz,
            sign_changed_if_translated=bool(np.sign(z-lo)!=np.sign(z-lo+dz))))
    return dict(packets=phase,points=points)


def image(run,e):
    buf=(run/"stream"/e["file"]).read_bytes()
    assert "sha256:"+sha(buf)==e["evidence"]
    with np.load(BytesIO(buf),allow_pickle=False) as z:
        return {k:z[k] for k in ("rgb","z","T","K")}


def compare(x,y):
    delta=abs(x["rgb"].astype(np.int16)-y["rgb"])
    return dict(any_channel_different=int((delta.max(axis=-1)>0).sum()),
                max_channel=int(delta.max()), mean_abs_channel=float(delta.mean()),
                equal={k:np.array_equal(x[k],y[k]) for k in ("z","K","T")})


def still():
    w=OUT.parent/"M01-R07BW4"
    run=Path("runs")/read(w/"checked.json")["run"]
    data=lines(run/"stream.jsonl")
    assert len(data)==4
    result={}
    for cam in ("d415","d435"):
        a,b = [e for e in data if e["camera"]==cam]
        assert a["state_id"]!=b["state_id"] and a["reference"]!=b["reference"]
        assert all(a[k]==b[k] for k in ("time_s","revision","tcp_m","quat_xyzw","contacts"))
        result[cam]=compare(image(run,a),image(run,b))
    return result


def exposure(sample):
    reply=sample["receipt"]
    p=Path("runs")/sample["run"]
    e,=[e for e in lines(p/"stream.jsonl") if e["revision"]==reply["selected_revision"]]
    out=read(OUT.parent/sample["job"]/"service"/(reply["used"]+".response.json"))
    assert e["state_id"]==out["source"]["snapshot_id"]
    assert out["image_sha256"]==reply["selected_image_sha"]
    event,=[v["result"] for v in read(p/"events.json")["calls"] if v["tool"]=="read_motion_index"]
    with np.load(BytesIO(b64decode(out["probability_npz_base64"],validate=True)),allow_pickle=False) as f:
        pmap=f["probability"]
    assert sha(pmap.astype("<f4").tobytes())==out["probability_array_sha256"]
    mask=pmap>=event["review"]["threshold"]
    component,=event["review"]["regions"]
    assert mask.sum()==component["pixels"]
    assert component["visible_median_m"]==sample["placement"]["observed_point"]
    return image(p,e), pmap, mask, out


def consequence(earlier, later):
    x,p,m,r=exposure(earlier)
    y,q,n,t=exposure(later)
    assert r["weights_sha256"]==t["weights_sha256"] and r["description"]==t["description"]
    def median(sample):
        return sample["placement"]["observed_point"]
    return dict(**compare(x,y), equal_input_tensor=r["input_tensor_sha256"]==t["input_tensor_sha256"],
        equal_response_array=r["probability_array_sha256"]==t["probability_array_sha256"],
        max_abs_response_delta=float(abs(p-q).max()),mask_difference_px=int((m!=n).sum()),
        area_px=[int(m.sum()),int(n.sum())],
        median_delta_um=1e6*math.dist(median(earlier),median(later)),
        final_centre_delta_um=1e6*math.dist(earlier["end_xyz"],later["end_xyz"]),
        placement_delta_um=1e6*(later["error_xy_m"]-earlier["error_xy_m"]),
        support_seconds=[r["supported_s"] for r in (earlier,later)])


def main():
    summary={}
    for i in range(101,105):
        tag="R07S"+str(i)
        s=summary[tag]=panda(tag)
        p=s["packets"]
        print(tag,p["sample_values"],p["receipt_values"],"max terminal mm",
              max(r["terminal_difference_mm"] for r in p["receipts"].values()),
              "sign changes",sum(x["sign_changed_if_translated"] for x in s["points"]),flush=True)
    save("phase.json",summary)
    data=read(OUT.parent/"I01-R07BE6"/"samples.json")
    pairs=read(OUT.parent/"I01-R07BE6"/"pairs.json")
    results={"same_time":still()}
    print("equal simulated time",results["same_time"],flush=True)
    for name in ("BL8-BL10","BL9-BL11","BL2R-BL10","BL4-BL11"):
        assert pairs[name]["same_physical_inputs"]
        a,b=name.split("-")
        results[name]=consequence(data[a],data[b])
        print(name,results[name],flush=True)
    save("impact.json",results)


if __name__=="__main__":
    main()
