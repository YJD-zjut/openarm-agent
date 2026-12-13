"""Build replayable archive in a new directory. Only allowlisted experiment JSON."""
import sys, hashlib, subprocess
from model14m import *
from check14m import check

check()
out = Path(sys.argv[1])
out.mkdir(exist_ok=False)
files = set(OUT.rglob("*.json"))
for k, p, t in jobs():
    files.update(Path(str(p) + "." + a + ".json") for a in ["request", "response"])
files.update(
    R / n for n in ["verify14/log.jsonl", "cross14/model/log.jsonl", "effects14.jsonl"]
)
files = sorted(files)


def sha(f):
    assert not f.is_symlink() and f.is_file()
    data = f.read_bytes()
    assert b"Bearer " not in data and b"OPENAI_API_KEY" not in data
    return hashlib.sha256(data).hexdigest()


(out / "paths.txt").write_text("".join(f"{f}\n" for f in files))
(out / "inner.sha256").write_text("".join(f"{sha(f)}  {f}\n" for f in files))
with (out / "paths.txt").open() as file, (out / "raw.tar.xz").open("xb") as dest:
    subprocess.run(
        ["tar", "-cJf", "-", "-T", "-"],
        stdin=file,
        stdout=dest,
        check=True,
        env=dict(os.environ, XZ_OPT="-2 -T2"),
    )
for f in ["scores.json", "scores_last.json", "cases.json", "cases_last.json"]:
    (out / f).write_bytes((OUT / f).read_bytes())
