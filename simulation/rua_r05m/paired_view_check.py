"""Independent fixed-source raw image/request comparison; never calls a model."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile


def main(cache, destination, ref, source):
    dest = Path(destination)
    dest.mkdir(exist_ok=False)
    prefix = 'simulation/rua_r05/'
    def blob(name):
        return subprocess.check_output(['git', '-c', 'gc.auto=0', '-C', cache,
                                        'show', ref + ':' + prefix + name])
    archive = blob('results/D140-141/originals.tar.xz')
    (dest / 'originals.tar.xz').write_bytes(archive)
    with tarfile.open(fileobj=io.BytesIO(archive)) as t:
        members = t.getmembers()
        names = [x.name for x in members if x.isfile()]
        assert len(set(names)) == len(names)
        for m in members:
            assert m.isfile() or m.isdir()
            assert not m.name.startswith('/') and '..' not in Path(m.name).parts
        t.extractall(dest / 'raw')
    files = {str(p.relative_to(dest / 'raw')): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in (dest / 'raw').rglob('*') if p.is_file()}
    protocol = json.loads(blob('protocol/D140-141.json'))
    out = dict(contributor='Monitor', peer_fixed=ref, source_fixed=source,
               archive_sha256=hashlib.sha256(archive).hexdigest(), bytes=len(archive),
               files=files, protocol=protocol, model_calls=0, physical_integrations=0,
               scope='Safe acquisition of fixed original raw package; subsequent comparisons separate.')
    Path(os.environ['R04_OUTPUT'], 'audit.json').write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    import sys
    main(*sys.argv[1:])
