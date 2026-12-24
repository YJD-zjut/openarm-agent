"""Read-only audit of delivered A17 feedback. Never send a request."""
import base64
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image

p = Path.home() / "evorua-r05-a17/simulation/runs/c51614bb3fd84045bcf5a0f5c7ff15b4"
load = lambda path: json.loads(path.read_bytes())
digest = lambda b: sha256(b).hexdigest()
out = Path(os.environ["R04_OUTPUT"])
rows, snapshots, earlier, seen = [], [], {}, set()
last = int(sys.argv[1]) if sys.argv[1] != "all" else max(int(f.name.split(".")[0]) for f in p.glob("*.request.json"))-1
for i in range(9,last+1):
    response = load(p/f"{i}.response.json")
    assert response["delivery"] == "reply_received"
    assert response["client_request_id"] not in seen
    seen.add(response["client_request_id"])
    messages = load(p/f"{i+1}.request.json")["messages"]
    for call in response["choices"][0]["message"].get("tool_calls",[]):
        k, = [k for k,x in enumerate(messages) if x.get("tool_call_id")==call["id"]]
        result = json.loads(messages[k]["content"])
        f = call["function"]
        entry = dict(turn=i, tool=f["name"], args=json.loads(f["arguments"]),
                     request=response["client_request_id"], tokens=response["usage"],
                     output_hash=digest(json.dumps(response["token_ids"]).encode()),
                     peak_bytes=response["peak_bytes"])
        rows.append(entry)
        if i in (9,10,11,13):
            entry["feedback"] = {key:result[key] for key in (
                "operation_number","status","error","reason","dispatched","transport_search",
                "stages","partial","actual_base","supplied_after_operation") if key in result}
        if i<15 or f["name"]!="get_robot_snapshot":
            continue
        sid = result["snapshot_id"]
        assert sid not in {x["id"] for x in snapshots}
        snap = dict(id=sid,turn=i,op=result["operation_number"],sim_s=result["clock"]["sample_s"],
                    delta_s=result["clock"]["delta_s"],tcp=result["tcp_position_base_m"])
        snapshots.append(snap)
        parts = messages[k+1]["content"]
        for j,cam in enumerate(("d415","d435")):
            assert parts[j*2]["text"]==cam
            image = base64.b64decode(parts[j*2+1]["image_url"]["url"].split(",",1)[1],validate=True)
            rgb = np.asarray(Image.open(io.BytesIO(image)).convert("RGB"))
            assert np.array_equal(rgb,np.asarray(Image.open(p/(sid+cam+".png")).convert("RGB")))
            depth = np.load(p/(sid+cam+".npy"),allow_pickle=False)
            ref,depth0 = earlier.setdefault(cam,(rgb,depth))
            delta = np.abs(rgb.astype(int)-ref)
            snap[cam] = dict(rgb=digest(rgb.tobytes()),depth=digest(depth.tobytes()),
                             depth_matches_first=np.array_equal(depth,depth0,equal_nan=True),
                             different_pixels=int(np.any(delta,axis=2).sum()),max_delta=int(delta.max()))
assert [rows[k]["feedback"].get("error") for k in (1,2)]==["operation_identity","stale_snapshot"]
for k in (0,4):
    feedback = rows[k]["feedback"]
    assert feedback["transport_search"]["first_failed_check_counts"]=={"transport_ik":9}
    assert not feedback["partial"] and not feedback["stages"]
summary = dict(through_response=last, paired_snapshots=len(snapshots),
               unique_times=len({x["sim_s"] for x in snapshots}),
               unique_positions=len({tuple(x["tcp"]) for x in snapshots}),
               unique_generation_sequences=len({x["output_hash"] for x in rows if x["turn"]>=15 and x["tool"]=="get_robot_snapshot"}))
for cam in earlier:
    summary[cam] = dict(rgb_unique=len({x[cam]["rgb"] for x in snapshots}),
                        depth_unique=len({x[cam]["depth"] for x in snapshots}),
                        max_changed_pixels=max(x[cam]["different_pixels"] for x in snapshots),
                        max_channel_delta=max(x[cam]["max_delta"] for x in snapshots))
print(summary)
(out/"audit.json").write_text(json.dumps(dict(summary=summary,rows=rows,snapshots=snapshots),indent=2)+"\n")
