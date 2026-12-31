"""Read-only simulated witness, no model, control request or professional worker.

Construct two subscriptions at the same simulation time across task changes.
The harness deliberately supplies identical user text twice. Never imported by
an autonomous policy. Both raw histories must stay explicitly accessible.
"""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from time import monotonic_ns

import numpy as np
from PIL import Image

from study import run
from rua_r06m.continuation import Pair
from .reader import MotionHistory

OUT = Path(os.environ["R04_OUTPUT"])
ASK = "Inspect the recorded views without moving."


class Witness(MotionHistory, Pair):
    def begin(self, sim, hist, events):
        h = super().begin(sim, hist, events)
        path = sim.run/"registration.json"
        reg = json.loads(path.read_bytes())
        reg.update(model="developer read-only fixture, no model",budget="no generative tokens")
        path.write_text(json.dumps(reg,indent=2))
        (OUT/"run").write_text(sim.run.name)
        return h


class Messages:
    def __init__(self):
        self.turn = 0

    def __call__(self, data):
        i = self.turn
        self.turn += 1

        def prior(t):
            m, = [m for m in data["messages"] if m.get("tool_call_id")==f"fixture-{t}"]
            return json.loads(m["content"])

        tool, args = None, {}
        if i in (0,4):
            tool, args = "watch_camera", dict(views=["d415","d435"])
        elif i in (2,5):
            tool = "index_motion_history"
            args = dict(reference=prior(0 if i==2 else 4)["reference"],camera="d435",selection="latest")
        elif i in (3,8,9):
            tool = "read_motion_index"
            args = dict(index_id=prior(5 if i==9 else 2)["index_id"],directory=True)
        elif i == 6:
            tool, args = "stop_watch",dict(reference=prior(4)["reference"])
        elif i in (10,11):
            tool = "read_watch_images"
            args = dict(reference=prior(0 if i==10 else 4)["reference"],revisions=[1,2])
        with (OUT/"decisions.jsonl").open("a") as f:
            print(json.dumps(dict(turn=i,ns=monotonic_ns(),tool=tool,args=args)),file=f)
        msg = dict(role="assistant",content="Fixture task boundary.")
        if tool:
            assert tool in {t["function"]["name"] for t in data["tools"]}
            msg.update(content="",tool_calls=[dict(type="function", id=f"fixture-{i}",
                        function=dict(name=tool,arguments=json.dumps(args)))])
        # Preserve the native test transport; these are dummy counters.
        return dict(profile="openarm-g-native",synthetic="reader witness only",capacity=4096,
                    usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
                    choices=[dict(finish_reason="tool_calls" if tool else "stop",message=msg)])


def inspect(p):
    doc = lambda k: json.loads((p/k).read_bytes())
    ev=doc("events.json")
    assert ev["termination"]=="stop" and not doc("operations.json")
    a,b=ev["research_followups"]
    assert a["sim_s"]==b["sim_s"] and a["task"]==b["task"]==ASK
    assert [a["after_turn"],b["after_turn"]]==[1,7]
    hist=doc("12.request.json")["messages"]
    results={}
    for call in ev["calls"]:
        sent, = [m for m in hist if m.get("tool_call_id")==call["id"]]
        assert call["schema"] and json.loads(sent["content"])==call["result"]
        results[call["i"]]=call["result"]
    first,again,new=(results[i] for i in (3,8,9))
    assert first["evidence"]==again["evidence"]
    assert again["reference"]!=new["reference"] and again["selected_state"]!=new["selected_state"]
    assert again["selected_s"]==new["selected_s"]==a["sim_s"]
    checks=[]
    for sample, expected in zip((first,again,new),[(0,1,1),(0,1,2),(1,1,2)],strict=True):
        actual=tuple(sample[k]["index"] for k in ("producer_task","index_task","consumer_task"))
        assert actual==expected
        assert sample["historical"] and sample["authorization"] is None and not sample["executed"]
        assert sample["selected_revision"]==2 and not sample["missing_revision_ranges"]
        assert sample["directory"][0]["camera_task"]==sample["producer_task"]
        checks.append(actual)
    images=[b64decode(x["image_url"]["url"].split(",",1)[1],validate=True)
            for m in hist if m["role"]=="user" and isinstance(m["content"],list)
            for x in m["content"] if x.get("type")=="image_url"][-4:]
    assert len(images)==4
    evidence=[]
    for pair,index in enumerate((again,new)):
        r=results[10+pair]
        assert not r["new_observation"] and not r["action_snapshot"]
        assert r["reference"]==index["reference"] and r["frames"][1]["evidence"]==index["evidence"]
        for j,rec in enumerate(r["frames"]):
            assert rec["camera"]==("d415","d435")[j] and rec["revision"]==j+1
            data=(p/"stream"/(rec["state_id"]+rec["camera"]+".npz")).read_bytes()
            assert "sha256:"+sha256(data).hexdigest()==rec["evidence"]
            with np.load(BytesIO(data),allow_pickle=False) as z:
                rgb=np.asarray(Image.open(BytesIO(images[2*pair+j])))
                assert np.array_equal(z["rgb"],rgb)
            evidence.append(dict(source=rec["evidence"],camera=rec["camera"],
                                 pixels=sha256(rgb.tobytes()).hexdigest()))
    summary=dict(run=p.name, simulated_time=a["sim_s"],scope_checks=checks,
                 references=[again["reference"],new["reference"]],exposures=evidence,
                 motion_requests=0,generative_requests=0,consumer="developer fixture")
    (OUT/"checked.json").write_text(json.dumps(summary,indent=2))
    print("verified",p.name,checks,summary["simulated_time"],flush=True)


if __name__ == "__main__":
    scene=Witness(task="Record both cameras, no movement.",semantic_port=19152,professional=None)
    try:
        root=run(OUT.name,model=Messages(),experiment=scene,effort="low",limit=None,
                 followup_tasks=(ASK,ASK))
    finally:
        scene.close_indices()
    inspect(root)
