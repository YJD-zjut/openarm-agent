"""Compare the historical frozen index against both stores, with no extraction."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile

root = Path(os.environ["OPENARM_SIM_ROOT"]) / "R04M-jobs"
out = Path(os.environ["R04_OUTPUT"])
index = root / "R04M-RB88/index.tsv"
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(index.read_bytes()) == "80b351a22f62946c7824b1473966340373b2ad4958db58ae87b072e806f49b18"
tags = ["RB03B","RB32D","RB43A","RB43C","RB51C"]
runs = {}
for tag in tags:
    job = root / ("R04M-" + tag)
    rid = (job / "log").read_text().split()[1]
    runs[rid] = tag, Path((job / "request").read_text().split()[2])
expected = {}
for row in index.read_text().splitlines():
    digest, size, name = row.split("\t")
    _, rid, rest = name.split("/",2)
    tag, base = runs[rid]
    if tag in ("RB32D","RB43A") and rest in ("evaluation.json","layers.json"):
        base = Path.home() / "evorua-r04b-reconcile/simulation"
    local = (base / name).read_bytes()
    assert (len(local), sha(local)) == (int(size), digest)
    key = tag + "/" + rest
    assert key not in expected
    expected[key] = (digest, size, name)
remote = {}
extra = []
cmd = "cd /data/vla/YJD_rua/experiments-lite/R04M-PWR01 && tar cf - " + " ".join(tags)
with subprocess.Popen(["ssh","-T","-oBatchMode=yes","-oRemoteCommand=none","evorua",cmd], stdout=subprocess.PIPE) as proc:
    with tarfile.open(fileobj=proc.stdout,mode="r|") as tar:
        for member in tar:
            if member.isdir():
                continue
            if member.name not in expected:
                extra.append(member.name)
                continue
            assert member.isfile() and member.name not in remote
            remote[member.name] = sha(tar.extractfile(member).read()), str(member.size)
    proc.stdout.read()
    assert proc.wait() == 0
external = {}
with (out/"cross.tsv").open("x") as f:
    for key, (digest,size,name) in expected.items():
        if key.endswith((".gz",".npy")) or ("/stream/" in key and key.endswith(".npz")):
            external[key] = int(size)
        a,b = remote.get(key, ("missing","missing"))
        print(name,key,digest,size,a,b,sep="\t",file=f)
miss = sorted(expected.keys()-remote.keys())
summary = dict(local=len(expected),remote=len(remote),unindexed=sorted(extra),missing=miss,
               external=len(external),external_bytes=sum(external.values()),
               mismatches=[k for k in remote if remote[k]!=expected[k][:2]])
(out/"audit.json").write_text(json.dumps(summary,indent=2)+"\n")
print(summary)
assert not summary["mismatches"] and not (external.keys()-remote.keys())
assert set(miss) == {t+"/"+f+".json" for t in ("RB32D","RB43A") for f in ("evaluation","layers")}
