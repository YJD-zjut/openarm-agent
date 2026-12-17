"""Offline single-state probes, one request per condition, never dispatch."""
import json
import time
from pathlib import Path
from scipy.spatial.transform import Rotation
from r01_v2_agent import sha, count, usage, send_http

root = Path("../../R01/b13")
root.mkdir()
raw = Path("../../R01/b12/6A.wire").read_bytes()
assert sha(raw) == json.loads(Path("../../R01/b12/freeze.json").read_text())[0]["sha"]
state = [json.loads(m["content"])["body"] for m in json.loads(raw)["messages"]
         if m["role"] == "tool" and "body" in json.loads(m["content"])][-1]
rotation = Rotation.from_quat(state["quat"])
probes = {
    "intent": "Without calling tools, state the immediate action you would choose and the intended change of world Z of the grip site (increase, decrease, unchanged or unknown). Do not give coordinates.",
    "minus": "Without calling tools, predict the sign of the commanded world Z change of the grip site for move current_tcp xyz_m=[0,0,-0.025] yaw_world_rad=0. Answer increase, decrease, unchanged or unknown.",
    "plus": "Without calling tools, predict the sign of the commanded world Z change of the grip site for move current_tcp xyz_m=[0,0,0.025] yaw_world_rad=0. Answer increase, decrease, unchanged or unknown.",
    "axis": "Coordinate information at this observation: one metre along positive local TCP Z corresponds to the following world XYZ displacement in metres: " + json.dumps(rotation.apply([0,0,1]).tolist())
}
manifest = {}
for name, text in probes.items():
    w = json.loads(raw)
    w["messages"][-1]["content"].append(dict(type="text", text=text))
    data = json.dumps(w).encode()
    (root/f"{name}.wire").write_bytes(data)
    n = count(w)
    assert 0 < n <= 32768-4096
    manifest[name] = dict(sha=sha(data), n=n, text=text)
(root/"manifest.json").write_text(json.dumps(manifest,indent=2))
for name, spec in manifest.items():
    data = (root/f"{name}.wire").read_bytes()
    assert sha(data) == spec["sha"]
    start = time.monotonic()
    status, b = send_http(data,75)
    (root/f"{name}.response").write_bytes(b)
    out = json.loads(b)
    assert status == 200 and out["model"] == "qwen4"
    m = out["choices"][0]["message"]
    row = dict(name=name, tokens=usage(spec["n"],out), seconds=time.monotonic()-start,
               answer=m["content"], calls=m.get("tool_calls"))
    with (root/"results.jsonl").open("a") as log:
        print(json.dumps(row),file=log)
    print(row,flush=True)
