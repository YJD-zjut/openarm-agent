"""Local research partition. Hash unpacked artifacts; do not publish raw images."""
import hashlib,json,sys
from pathlib import Path
for folder in map(Path,sys.argv[1:]):
    for p in sorted(folder.rglob('*')):
        if p.is_file():
            print(json.dumps(dict(run=folder.name,key=p.relative_to(folder).as_posix(),
                                  size=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())))
