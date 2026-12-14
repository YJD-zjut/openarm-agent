"""Lossless archive of allowlisted simulation outputs."""
from pathlib import Path
from replay16 import R, rows
import hashlib
import subprocess, sys

out = Path(sys.argv[1])


def pack(name, n):
    entries = rows(name + ".jsonl")
    assert len(entries) == n
    files = [R / f"{name}.jsonl"]
    for r in entries:
        d = R / r["run"]
        assert (d / "physics.npz").is_file()
        files.extend(sorted(d.iterdir()))
    assert all(
        p.is_file()
        and not p.is_symlink()
        and p.suffix in [".json", ".jsonl", ".npy", ".npz", ".png"]
        for p in files
    )
    (out / files[0].name).write_bytes(files[0].read_bytes())
    manifest = out / (name + ".sha256")
    manifest.write_text(
        "".join(
            hashlib.sha256(p.read_bytes()).hexdigest() + "  " + str(p) + "\n"
            for p in files
        )
    )
    with subprocess.Popen(
        ["tar", "cf", "-", "-T", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as tar:
        with (out / (name + ".tar.xz")).open("xb") as fd:
            xz = subprocess.Popen(
                ["xz", "--lzma2=preset=1,dict=256MiB", "-T1"],
                stdin=tar.stdout,
                stdout=fd,
            )
            tar.stdin.write("".join(str(p) + "\n" for p in files).encode())
            tar.stdin.close()
            assert tar.wait() == 0 and xz.wait() == 0
    print(name, (out / (name + ".tar.xz")).stat().st_size)


if __name__ == "__main__":
    pack(sys.argv[2], int(sys.argv[3]))
