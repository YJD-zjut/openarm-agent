"""Package the missing R04 server pair for a second reader. Never dispatch."""
import hashlib
import json
import os
from pathlib import Path
import tarfile

out = Path(os.environ["R04_OUTPUT"])
server = Path(os.environ["OPENARM_SIM_ROOT"]) / "R04M-jobs/R04M-PWR01/return/16G0"
client = Path.home() / "evorua-r04b-check/simulation/runs/d1180fbc0c964cc1ab5bc5efe4bb4f40"
key = "5f5d854374304065bb021e436ff55c76"
files = [server / (key + ext) for ext in (".wire", ".response")]
paths = files + [client / ("52." + ext + ".json") for ext in ("request", "response")]
wire, reply, request, receipt = [json.loads(path.read_bytes()) for path in paths]
cid = receipt["client_request_id"]
assert wire == dict(request, client_request_id=cid)
assert receipt["error"] == "delivery_unknown" and receipt["delivery"] == "unknown"
assert reply["bridge_request_id"] == key and reply["client_request_id"] == cid
assert (request["model"], reply["model"]) == ("qwen4", "Qwen3.5-4B")
assert reply["profile"] == request["profile"] == "openarm-g-native"
assert reply["revision"] == "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"
assert reply["choices"][0]["finish_reason"] == "tool_calls"
n = len(reply["token_ids"])
p = reply["prompt_tokens"]
assert reply["usage"] == dict(prompt_tokens=p, completion_tokens=n, total_tokens=p+n)
assert p+n <= reply["capacity"]
with tarfile.open(out / "pair.tar.xz", "x:xz") as tar:
    for path in files:
        info = tarfile.TarInfo(path.name)
        info.size = path.stat().st_size
        with path.open("rb") as stream:
            tar.addfile(info, stream)
with tarfile.open(out / "pair.tar.xz", "r:xz") as tar:
    assert tar.getnames() == [path.name for path in files]
    for path in files:
        assert tar.extractfile(path.name).read() == path.read_bytes()
sha = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths+[out/"pair.tar.xz"]}
audit = dict(sha256=sha, client=receipt, service_usage=reply["usage"], revision=reply["revision"],
             proposed=[x["function"]["name"] for x in reply["choices"][0]["message"]["tool_calls"]])
(out/"audit.json").write_text(json.dumps(audit, indent=2)+"\n")
print(sha["pair.tar.xz"])
