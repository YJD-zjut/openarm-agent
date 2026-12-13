"""V0.5 frozen state contrasts and separate interactive transfers."""
import fcntl
import random
import subprocess
import sys
from probe05 import HERE, json, put, frozen, ARMS
from fixtures04 import fixture
from trial04 import Arm04, run
from state05 import SEM, enrich

ROOT = HERE / "runs" / "desktop05"
# Each geometry has both a nominal and a missed closure. Fields are not in the prompts.
PAIRS = [
    ((0.003, -0.116, 0.035), 0.004, 0.048, False),
    ((-0.004, -0.123, -0.048), -0.007, 0.057, False),
    ((0.006, -0.125, 0.052), 0.011, 0.069, True),
    ((-0.006, -0.115, -0.025), -0.012, 0.051, False),
    ((0.002, -0.128, 0.063), 0.006, 0.073, True),
]
TASKS = [
    ("P4", "heldout", 2501, 14),
    ("F2", "transfer", 2502, 12),
    ("B2", "S07", 2503, 10),
    ("B2", "S06", 2504, 10),
    ("P4", "heldout", 2505, 14),
    ("V4", "S05", 2506, 12),
    ("B2", "multi", 2507, 10),
    ("F2", "transfer", 2508, 12),
]


class Transfer(Arm04):
    def started(self, sim):
        put(self.slot / "run.json", dict(run=sim.run.name))

    def begin(self, sim, hist, ev):
        hist = super().begin(sim, hist, ev)
        if self.slot.name == "S2":
            hist[0]["content"] += SEM
        return hist

    def call(self, sim, n, a, ev):
        r = super().call(sim, n, a, ev)
        if self.slot.name == "S2" and "joint_state" in r:
            enrich(r)
        return r


def block(i):
    dest = ROOT / f"f{i}"
    if not dest.exists():
        dest.mkdir()
        pos, off, rise, mask = PAIRS[i // 2 if i < 10 else i - 10]
        miss = (i % 2) ^ ((i // 2) % 2)
        try:
            f = fixture(
                2301 + i,
                offset=off,
                mask=mask,
                xy_yaw=pos,
                rise=rise,
                open_control=i >= 10,
                height=0.054 + 0.001 * (i // 2) if miss or i >= 10 else 0,
                slot=dest,
            )
            if json.loads((f / "window.json").read_text())["interrupted"]:
                put(dest / "stop.json", dict(reason="guard"))
        except Exception as exc:
            put(dest / "stop.json", dict(reason=repr(exc)))
    if not (dest / "stop.json").exists():
        f = HERE / "runs" / json.loads((dest / "fixture.json").read_text())["run"]
        arms = random.Random(872 + i).sample(ARMS, len(ARMS))
        frozen(f, dest, arms)
    if i < len(TASKS):
        for mode in ["S0", "S2"] if i % 2 == 0 else ["S2", "S0"]:
            slot = ROOT / f"n{i}" / mode
            if slot.exists():
                continue
            slot.mkdir(parents=True)
            exp = Transfer(*TASKS[i])
            exp.slot = slot
            run(f"n{i}-{mode}", experiment=exp)
    (dest / "done").touch()


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    lock = (ROOT / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    version = ROOT / "version.json"
    if version.exists():
        assert json.loads(version.read_text())["version"] == rev
    else:
        put(version, dict(version=rev))
    for i in range(12):
        block(i)
