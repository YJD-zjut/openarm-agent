"""A subscriber enabled *after* the previous operation. No motion or model.

Replay only the first archived BL8 decision prefix. The new reader's own
journal belongs to this job. Original frame bytes are opened read-only.
"""
import json
import os
from pathlib import Path
from hashlib import sha256

from .reader import Reader
from rua_r07m.pull import task_ref


def replay():
    out = Path(os.environ["R04_OUTPUT"])
    original = out.parent/"M05-R07BL8"
    run = (original/"run").read_text().strip()
    p = Path("runs")/run
    src = json.loads((p/"events.json").read_bytes())
    take, = (c["result"] for c in src["calls"] if c["tool"]=="read_motion_index")
    boundary, = src["research_followups"]
    assert take["selected_s"] < boundary["sim_s"] == take["latest_s"]
    lines = (p/"stream.jsonl").read_bytes().splitlines(keepends=True)[:take["through_revision"]]
    row = json.loads(lines[take["selected_revision"]-1])
    assert row["evidence"]==take["evidence"] and row["reference"]==take["reference"]
    replica=out/run
    replica.mkdir()
    (replica/"stream").symlink_to((p/"stream").resolve(),target_is_directory=True)
    (replica/"stream.jsonl").write_bytes(b"".join(lines))
    now=task_ref(src)
    index=Reader(replica,take["reference"],("d415",),"d415",now,"change",None,None,False)
    try:
        got=index.read(len(lines),now)
    finally:
        index.close()
    assert got["status"]=="read" and got["authorization"] is None and not got["executed"]
    assert all(take[k]==got[k] for k in ("selected_revision","selected_s","selected_state",
                                         "evidence","latest_revision","latest_state"))
    proof=dict(run=run,observations=len(lines),prefix_sha256=sha256(b"".join(lines)).hexdigest(),
               original_task=take["producer_task"], switch_after_turn=boundary["after_turn"],
               switch_s=boundary["sim_s"],late_attachment=now,
               result=got, attributed_to_wrong_task=got["producer_task"]==now)
    (out/"backlog.json").write_text(json.dumps(proof,indent=2,allow_nan=False))
    print(run,len(lines),got["selected_s"],"<",boundary["sim_s"],
          "attribution",got["producer_task"],"late attachment",now,flush=True)
    return proof


if __name__=="__main__":
    replay()
