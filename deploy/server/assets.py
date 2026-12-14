"""Prepare only whitelisted local assets. Never ingest a whole runs directory."""
import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE / "assets.sha256"
LIB = Path("lib/python3.10/site-packages/libero/libero")
SUB = ("assets", "init_files", "bddl_files")


def need(ok, msg):
    if not ok:
        raise RuntimeError(str(msg))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(ws):
    for sub in SUB:
        base = ws / "v10/benchmark" / LIB / sub
        need(base.is_dir(), base)
        for f in sorted(base.rglob("*")):
            if f.is_file() and f.suffix != ".part" and "__pycache__" not in f.parts:
                yield Path("libero") / sub / f.relative_to(base), f
    yield Path("stock.urdf"), ws / "stock.urdf"
    sim = ws / "prod/simulation"
    for rel in [Path("intrinsics.json")] + [
        Path("runs/cross14") / str(n) / name
        for n in range(1810, 1816)
        for name in ("cameras.json", "source.json", "states.npy", "task.bddl")
    ]:
        yield Path("simulation") / rel, sim / rel
    yield Path("reference/P.jsonl"), sim / "runs/b93875cec45242a9a94f3037b7fe64de/evaluation/trace.jsonl"


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    need(not dst.is_symlink(), dst)
    if dst.exists():
        need(digest(src) == digest(dst), f"existing file differs: {dst}")
    else:
        with dst.open("xb") as out, src.open("rb") as stream:
            shutil.copyfileobj(stream, out)


def check(root, index=INDEX):
    names = set()
    for line in index.read_text().splitlines():
        expected, name = line.split("  ", 1)
        path = root / name
        need(path.resolve().is_relative_to(root.resolve()) and digest(path) == expected, name)
        names.add(name)
    return names


def main():
    action, src, dst = sys.argv[1:]
    src, dst = Path(src).resolve(), Path(dst).resolve()
    if action == "export":
        dst.mkdir(mode=0o700)
        for key, f in files(src):
            need(f.resolve().is_relative_to(src), f)
            copy(f, dst / key)
        check(dst)
        return
    need(action in ("stage", "verify"), action)
    names = check(src)
    need({str(f.relative_to(src)) for f in src.rglob("*") if f.is_file()} == names, "unexpected files")
    check(dst / "assets", HERE / "openarm-v1.sha256")
    base = dst / "v10/benchmark" / LIB
    need(base.is_dir(), base)
    for name in sorted(names):
        top, _, tail = name.partition("/")
        target = {"libero": base, "simulation": dst / "prod/simulation"}.get(top, dst / top) / tail
        need(target.resolve().is_relative_to(dst), target)
        if action == "stage":
            copy(src / name, target)
        need(digest(target) == digest(src / name), target)
    for sub in SUB:
        actual = {"libero/" + str(p.relative_to(base)) for p in (base / sub).rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts}
        need(actual == {s for s in names if s.startswith("libero/" + sub + "/")}, sub)
    conf = dst / "v10/lcfg/config.yaml"
    if action == "verify":
        need(conf.is_file(), conf)
    conf.parent.mkdir(parents=True, exist_ok=True)
    paths = dict(assets=base/"assets", benchmark_root=base, bddl_files=base/"bddl_files",
                 init_states=base/"init_files", datasets=dst/"datasets")
    paths["datasets"].mkdir(exist_ok=True)
    text = "".join(f"{k}: {v}\n" for k, v in paths.items())
    if conf.exists():
        need(conf.read_text() == text, conf)
    else:
        with conf.open("x") as out:
            out.write(text)


if __name__ == "__main__":
    main()
