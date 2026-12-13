"""Archive specified artifacts only. Keep prior archives and external assets separate."""
from pathlib import Path
import json, hashlib, subprocess

root = Path("runs")
out = Path("../../v14/release")
out.mkdir(exist_ok=True)
paths = {
    root / k
    for k in [
        "identity14",
        "cross14",
        "decisions14",
        "reuse14.json",
        "windows14",
        "verify14",
        "effects14.jsonl",
        "payload14.jsonl",
        "dev14",
        "dev14b",
        "dev14c",
        "dev14d",
    ]
}
for group, n in [("branches14", 16), ("route14", 4), ("detour14", 4)]:
    p = root / (group + ".jsonl")
    paths.add(p)
    rows = [json.loads(l) for l in p.read_text().splitlines()]
    assert len(rows) == n
    paths.update(root / r["run"] for r in rows)
files = sorted(
    {f for p in paths for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file()}
)
assert all(
    f.suffix in (".png", ".json", ".npy", ".npz", ".bddl", ".jsonl")
    and not f.is_symlink()
    for f in files
)
for p in [
    "decisions14/scores.json",
    "decisions14/pairs.json",
    "cross14/metrics.json",
    "verify14/score.json",
    "verify14/pairs.json",
    "effects14.jsonl",
    "branches14.jsonl",
    "route14.jsonl",
    "detour14.jsonl",
    "payload14.jsonl",
    "reuse14.json",
]:
    (out / p.replace("/", "_")).write_bytes((root / p).read_bytes())
(out / "paths.txt").write_text("".join(str(f) + "\n" for f in files))
(out / "inner.sha256").write_text(
    "".join(
        hashlib.sha256(f.read_bytes()).hexdigest() + "  " + str(f) + "\n" for f in files
    )
)
subprocess.run(
    [
        "bash",
        "-o",
        "pipefail",
        "-c",
        f"tar -cf - -T {out}/paths.txt | xz -T4 -2 | split -d -a 4 -b 3700000 - {out}/raw.xz.",
    ],
    check=True,
)
