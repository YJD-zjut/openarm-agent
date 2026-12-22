"""Reconstruct sparse images, recordings, API exposure and actual original requests."""
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
import base64
import hashlib
import io
import json
import os
import sys
from PIL import Image
import numpy as np
from rua_perception.observation import Identity
from rua_r05m.evidence import window
from rua_r04b.review import fetch


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pixels(data):
    im=Image.open(io.BytesIO(data)).convert("RGB")
    return sha(im.tobytes())


def audit(p):
    bodies={x.stem.split(".")[0]:json.loads(x.read_bytes())["measurement"] for x in p.glob("*.body.json")}
    memory=SimpleNamespace(body=lambda sid:dict(measurement=bodies[sid]))
    archive=SimpleNamespace(snap=None,memory=memory,cameras_by_id={})
    for sid,body in bodies.items():
        for camera in ("d415","d435"):
            arr=np.asarray(Image.open(p/(sid+camera+".png")).convert("RGB"))
            ident=Identity(sid,sid,camera,body["time_s"],body["frame"],"restored_sparse_snapshot")
            archive.cameras_by_id[sid,camera]=SimpleNamespace(rgb=arr,identity=ident)
    events=json.loads((p/"events.json").read_bytes())
    wires=[]
    by_rgb=defaultdict(list)
    textual=defaultdict(list)
    reads=[]
    n=len(events["requests"])
    assert sorted(int(f.name.split(".")[0]) for f in p.glob("*.request.json"))==list(range(n))
    for i in range(n):
        raw=(p/f"{i}.request.json").read_bytes()
        wire=json.loads(raw)
        reply=(p/f"{i}.response.json").read_bytes()
        r=json.loads(reply)
        assert r["choices"] and r["usage"]==events["requests"][i]["usage"]
        visible=[t["function"]["name"] for t in wire["tools"] if t["function"]["name"] in (
                 "read_watch","watch_camera","watch_pixel","observation_window","read_watch_images",
                 "snapshot_catalog","review_snapshot","read_recorded_region","sample_evidence","compare_views")]
        for c in r["choices"][0]["message"].get("tool_calls") or []:
            if c["function"]["name"] in visible:
                reads.append(dict(turn=i,call=c["function"]))
        imgs=[]
        for m in wire["messages"]:
            content=m.get("content")
            if isinstance(content,list):
                for part in content:
                    if part.get("type")!="image_url":continue
                    data=base64.b64decode(part["image_url"]["url"].split(",",1)[1],validate=True)
                    h=pixels(data)
                    by_rgb[h].append(i)
                    imgs.append(h)
            if m["role"]=="tool":
                for sid in bodies:
                    if sid in str(content):textual[sid].append(i)
        wires.append(dict(turn=i,request=sha(raw),response=sha(reply),bound_reply=r.get("delivery"),
                    image_digests=imgs,visible_read_tools=visible))
    frames=window(archive,1.,5.)["frames"]
    for row in frames:
        k=row["snapshot_id"]
        c=row["camera"]
        restored=fetch(archive,k,c)
        encoded=restored["_images"][-1]["image_url"]["url"].split(",",1)[1]
        original=(p/(k+c+".png")).read_bytes()
        h=pixels(original)
        assert pixels(base64.b64decode(encoded))==h and restored["action_snapshot"] is False
        row.update(png_sha256=sha(original),pixel_digest=h,
                   mentions_in_tool_messages=sorted(set(textual[k])),
                   pixel_matches_in_model_requests=by_rgb[h],offline_fetch_only=True)
    stream=p/"stream.jsonl"
    measured=sum(1 for line in stream.read_text().splitlines() if "revision" in json.loads(line)) if stream.exists() else None
    return dict(run=p.name,actor="original autonomous model",scope="common diagnostic interval 1..5, not retrospective rescoring",
                original_termination=events["termination"],total_wires=n,subscription_file_revisions=measured,
                returned_elapsed=[r["result"]["elapsed"] for r in events["calls"] if "elapsed" in r["result"]],
                interval_sparse_images=frames,selected_reads=reads,requests=wires,
                evidence_boundary="Full decoded pixel equality detects the original unmodified RGB image only. A text mention, matching hash, or synthetic fetch does not establish correct visual use. No absent recording is counted as a recorded zero.")


def main(paths):
    results={}
    for path in paths:
        label,folder=path.split("=",1)
        a=audit(Path(folder))
        assert label not in results and a["run"] not in {r["run"] for r in results.values()}
        results[label]=a
        print(label,a["total_wires"],[(round(x["sim_s"],3),x["camera"],
           x["mentions_in_tool_messages"][:1],x["pixel_matches_in_model_requests"]) for x in a["interval_sparse_images"]],flush=True)
    (Path(os.environ["R04_OUTPUT"])/"audit.json").write_text(json.dumps(results,indent=2))


if __name__=="__main__":
    main(sys.argv[1:])
