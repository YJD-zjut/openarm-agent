"""F255 offline upstream tests. No simulated body, pytests run in a child."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

REV='ccd1801ebec262ad5764af163519c14260c943a4'
SUITES=['osc_transit','depth_world','depth_world_arms','depth_esdf']


def main(root):
    directory=Path(os.environ['R04_OUTPUT'])
    paths=[f'tests/ora/environment/controllers/test_{n}.py' for n in SUITES]
    pinned=subprocess.check_output(['git','ls-tree','-r',REV],cwd=root).decode().splitlines()
    blobs={p:h.split()[-1] for s in pinned for h,p in [s.split('\t',1)]}
    files={}
    for p in sorted(root.rglob('*')):
        if not p.is_file() or '.git' in p.parts or p.suffix not in ('.json','.py'):continue
        name=p.relative_to(root).as_posix()
        if subprocess.check_output(['git','hash-object',name],cwd=root).decode().strip()!=blobs[name]:
            raise ValueError('source drift '+name)
        files[name]=hashlib.sha256(p.read_bytes()).hexdigest()
    env=dict(PYTHONPATH=str(root),PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',OPENBLAS_NUM_THREADS='1',
             OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',
             PATH='/usr/bin:/bin',HOME=str(directory))
    result=subprocess.run([sys.executable,'-B','-m','pytest','--import-mode=importlib','-p','no:cacheprovider',
        '--basetemp',str(directory/'tmp'),'-v','--tb=short',*paths],cwd=root,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env,text=True,timeout=150)
    with (directory/'tests.log').open('x') as f:f.write(result.stdout)
    return dict(revision=REV,python=sys.version,exit=result.returncode,files=files,
        suites=paths,outcomes=[line for line in result.stdout.splitlines() if '::' in line and 'test_' in line],
        summary=result.stdout.splitlines()[-1])


if __name__=='__main__':
    print(json.dumps(main(Path(sys.argv[1]).resolve()),indent=1))
