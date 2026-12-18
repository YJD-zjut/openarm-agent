"""Offline D-I00 handoff. Run from simulation/ in a Git checkout."""
import gzip
import hashlib
import json
from pathlib import Path

def check():
    root = Path("r03d_data/I00")
    loaded = json.loads(Path("r02_evidence/S-runtime/S03-loaded/files.json").read_text())
    records = json.loads((root/"manifest.json").read_text())
    names = set()
    for path, info in records.items():
        p = Path(path)
        raw = p.read_bytes()
        if p.suffix == ".gz":
            assert hashlib.sha256(raw).hexdigest() == info["compressed"]
            raw = gzip.decompress(raw)
            name = p.stem.removeprefix("S03-loaded-")
            assert loaded["evaluation/"+name] == info["sha256"]
        else:
            name = p.parts[-3]
        names.add(name)
        assert len(raw.splitlines()) == info["lines"]
        assert hashlib.sha256(raw).hexdigest() == info["sha256"]
    assert names == {"pairs.jsonl","boundary.jsonl","a11.jsonl","S04-b7","S04-b9"}
    old = Path("../research/r03_monitor")
    assert (root/"controls").read_bytes() == (old/"spatial_controls_output.json").read_bytes()
    a = json.loads((root/"sample").read_text())
    b = json.loads((old/"spatial_sample_output.json").read_text())
    for camera in a["views"]:
        for k in ("visible_world_point_m","reprojection_error_px"):
            x,y = [t["views"][camera].pop(k) for t in (a,b)]
            print(camera,k,max(abs(i-j) for i,j in zip(x,y,strict=True)) if isinstance(x,list) else abs(x-y))
    assert a == b
    print("5 logs verified; numerical differences reported, no tolerance assumed")

if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O")
    check()
