"""Offline B11. Join original calls, feedback and subsequent request bodies."""
import hashlib
import json
from pathlib import Path

import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation

p = Path("runs/54e726d85c87469397d6b88636dcb3bd")
events = [json.loads(line) for line in next(p.glob("b188*.jsonl")).read_text().splitlines()]
pre = [e for e in events if e["kind"] == "preflight"]
assert len(pre) == 17 and not (p / "17.response").exists()
body = None
moves, hits, spent = [], [], 0
for turn, e in enumerate(pre, 1):
    raw = (p / f"{turn}.wire").read_bytes()
    assert e["turn"] == turn and e["spent"] == spent
    assert hashlib.sha256(raw).hexdigest() == e["wire"]
    if turn == 17:
        break
    response = json.loads((p / f"{turn}.response").read_bytes())
    spent += response["usage"]["total_tokens"]
    following = json.loads((p / f"{turn+1}.wire").read_bytes())
    for call in response["choices"][0]["message"]["tool_calls"]:
        args = json.loads(call["function"]["arguments"])
        ack, = [json.loads(msg["content"]) for msg in following["messages"]
                if msg.get("tool_call_id") == call["id"]]
        if call["function"]["name"] != "move":
            continue
        assert ack["status"] == "motion_completed"
        new = ack["body"]
        row = dict(turn=turn, feedback_in_sent_request=turn < 16,
                   step=new["steps"], world_z=new["eef"][2], frame=args["frame"])
        if body is not None:
            assert args["frame"] == "current_tcp"
            predicted = Rotation.from_quat(body["quat"]).apply(args["xyz_m"])
            delta = np.subtract(new["eef"], body["eef"])
            assert np.allclose(predicted-delta, ack["target_minus_actual_world_m"], atol=1e-6)
            row.update(local=args["xyz_m"], predicted_dz=predicted[2], actual_dz=delta[2])
        moves.append(row)
        body = new

# Independent privileged geometry used only after the run.
model = mj.MjModel.from_xml_path(str(p/"actual.xml"))
data = mj.MjData(model)
state = json.loads((p/"evaluation/trace.jsonl").read_text().splitlines()[9])["state"]
data.qpos[:] = state[1:1+model.nq]
mj.mj_fwdPosition(model, data)
with np.load(p/"1.npz", allow_pickle=False) as obs:
    for call in json.loads((p/"1.response").read_bytes())["choices"][0]["message"]["tool_calls"]:
        a = json.loads(call["function"]["arguments"])
        assert a["camera"] == "agentview"
        xy = [a["x"], a["y"]]
        T = obs["agentview_T"]
        ray = T[:3,:3] @ np.linalg.solve(obs["agentview_K"], xy+[1.])
        ids = np.empty(1, np.int32)
        dist = mj.mj_ray(model, data, T[:3,3].copy(), ray, np.array([0,1,1,1,1,1],np.uint8), 1,-1,ids)
        assert dist > 0
        hits.append([xy, model.body(model.geom_bodyid[ids[0]]).name])
print(json.dumps(dict(spent=spent, next_flat=e["flat"], hits=hits, moves=moves),indent=2))
