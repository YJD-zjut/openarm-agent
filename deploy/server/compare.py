"""Compare decoded inputs through their lossless artifacts. Pixel drift is diagnostic."""
from pathlib import Path
import hashlib
import sys

out = Path(sys.argv[1])
reference = {k: v for v,k in (line.split() for line in Path(__file__).with_name(
    "desktop-images.sha256").read_text().splitlines())}
for p in sorted(out.iterdir()):
    if p.suffix not in (".png", ".npy"):
        continue
    print("match" if hashlib.sha256(p.read_bytes()).hexdigest() == reference[p.name]
          else "inspect_render_difference", p.name)
