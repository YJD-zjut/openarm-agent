"""Immutable blocks. On interruption preserve the session, do not select a replacement."""
from judge04 import *
from fixtures04 import fixture
import fcntl, subprocess, os

ROOT04 = HERE / "runs" / "desktop04"
# Each block is archived independently.
def order(i):
    seq = ["B0", "B1", "B3", "B2"]
    return seq[i % 4 :] + seq[: i % 4]


SCHEDULE = {}
for i in range(10):
    cases = [("P4", "heldout", 1401 + i, 14), ("F2", "transfer", 1401 + i, 12)]
    if i % 2:
        cases.reverse()
    SCHEDULE["body" + str(i)] = cases
    mode = [
        "heldout",
        "lost_depth",
        "stress",
        "multi",
        "heldout",
        "lost_depth",
        "stress",
        "multi",
        "guard",
        "heldout",
    ][i]
    SCHEDULE["aeg" + str(i)] = [(g, mode, 1501 + i, 10) for g in order(i)]
# physical probes. Each is generated once and reused for all four feedback channels.
FIX = [
    dict(offset=0.002),
    dict(height=0.055),
    dict(offset=0.014, mask=True),
    dict(height=0.057, offset=0.01),
    dict(mu=0.075, mass=0.175),
    dict(mu=0.01, mass=0.19),
    dict(height=0.058, mask=True),
    dict(offset=-0.014),
    dict(height=0.06),
    dict(offset=0.009, mask=True),
]


class Selected(Arm04):
    def started(self, sim):
        put(self.slot / "run.json", dict(run=sim.run.name))


def batch(block):
    ROOT04.mkdir(parents=True, exist_ok=True)
    key = ROOT04 / "version.json"
    version = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if key.exists():
        if json.loads(key.read_text())["version"] != version:
            raise RuntimeError("frozen revision mismatch")
    else:
        put(key, dict(version=version))
    out = ROOT04 / block
    out.mkdir(exist_ok=True)
    if block.startswith("judge"):
        i = int(block[5:])
        src = out / "fixture.json"
        if not src.exists():
            if (out / "fixture.started").exists():
                raise RuntimeError("inspect incomplete fixture")
            (out / "fixture.started").touch()
            f = fixture(1601 + i, **FIX[i])
            put(src, dict(run=f.name))
        f = HERE / "runs" / json.loads(src.read_text())["run"]
        for g in order(i):
            if (out / g).exists():
                continue
            print(block, g, f.name, flush=True)
            judge(f, g, out / g)
    else:
        for g, scene, seed, budget in SCHEDULE[block]:
            slot = out / g
            if slot.exists():
                continue
            slot.mkdir()
            arm = Selected(g, scene, seed, budget)
            arm.slot = slot
            run(block + "-" + g, experiment=arm)
    (out / "done").touch()


if __name__ == "__main__":
    ROOT04.mkdir(parents=True, exist_ok=True)
    lock = (ROOT04 / "batch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    for key in sys.argv[1:] or [
        p + str(i) for i in range(10) for p in ("body", "judge", "aeg")
    ]:
        if not (ROOT04 / key / "done").exists():
            batch(key)
