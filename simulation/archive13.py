"""Local reproducible compressed archive. Explicit allowlist, no credential/config trees."""
from audit13 import *
from summarize13 import export
from hashlib import sha256
import subprocess, re

v = Path("../../v13")
out = v / "release"
out.mkdir(exist_ok=True)
stats = export(out)
assert sum(stats[g]["n"] for g in ("historical", "heldout")) == 24
assert stats["development"]["n"] == 6
assert len(list(servo())) == 74
paths = {
    root / n
    for n in [
        "engine13",
        "resume13",
        "evidence13",
        "servo13.jsonl",
        "pd13.jsonl",
        "restore13.jsonl",
        "reuse13.jsonl",
    ]
}
for r in list(rows()) + list(servo()):
    paths.add(root / r["run"])
for log in ["run", "resume", "probe", "restore", "pd", "reuse", "evidence"]:
    p = v / (log + ".log")
    paths.update(root / k for k in re.findall(r"/runs/([a-f0-9]{32})", p.read_text()))
    (out / p.name).write_bytes(p.read_bytes())
paths.add(root / "fused11" / "p3" / "run.json")
paths.add(root / read(root / "fused11" / "p3" / "run.json")["run"])
for record in readlines(root / "reuse13.jsonl"):
    p = root / record["source"] / record["case"] / "run.json"
    paths.update([p, root / read(p)["run"] / "history.json"])
files = sorted(
    {f for p in paths for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file()}
)
assert not any(
    p.is_symlink() or p.suffix not in {".npz", ".png", ".json", ".jsonl", ".failure"}
    for p in files
), set(p.suffix for p in files)
(out / "paths.txt").write_text("".join(str(p) + "\n" for p in files))
(out / "inner.sha256").write_text(
    "".join(sha256(p.read_bytes()).hexdigest() + "  " + str(p) + "\n" for p in files)
)
subprocess.run(
    [
        "bash",
        "-o",
        "pipefail",
        "-c",
        f"tar -cf - -T {out}/paths.txt | xz -T3 -2 | split -d -a 4 -b 3700000 - {out}/raw.xz.",
    ],
    check=True,
)
