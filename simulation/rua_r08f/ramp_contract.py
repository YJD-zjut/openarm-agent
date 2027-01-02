"""Exercise unmodified ORA fake-plant tests in a separate, offline interpreter."""
from pathlib import Path
from hashlib import sha256
import os,subprocess,sys,json
from .episode_check import check


UPSTREAM='ccd1801ebec262ad5764af163519c14260c943a4'
TEST='tests/ora/environment/backends/robodojo/test_robodojo_trajectory.py'
PINS={TEST:'d1fc1e34b0ab5c62c47123a761dab0be321eb789',
      'ora/contracts/joint_trajectory.py':'74564d12da49a3ff1a63d58a68422ede335d37db',
      'ora/environment/backends/robodojo/gripper_ramp.py':'3b892f1de271a1b07bc9bc782a9cf7bef0d8f582',
      'ora/environment/backends/robodojo/common.py':'93645ad80f1f98a7d917e64bf1d026da16698342',
      'ora/environment/backends/robodojo/trajectory.py':'4d8e25c728820e2eea41e2f1eecebf148b4ec05f'}


def run(folder,job):
    check(__debug__ and job.name.startswith('R08OF298'),'job')
    git=folder.parent/'carry-253/ora'
    # All upstream Python sources must be from the same revision.
    tree=subprocess.check_output(['git','-C',str(git),'ls-tree','-r',UPSTREAM],text=True)
    blobs={r.split('\t',1)[1]:r.split()[2] for r in tree.splitlines() if '\t' in r}
    files=sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*.py'))
    check(set(files)>=PINS.keys() and all(PINS[k]==blobs[k] for k in PINS),'source')
    hashes=subprocess.check_output(['git','hash-object','--stdin-paths'],cwd=folder,
                                   input=''.join(f+'\n' for f in files),text=True).splitlines()
    check(hashes==[blobs[k] for k in files],'local patch')
    with (job/'sources.json').open('x') as f:json.dump(dict(zip(files,hashes)),f,indent=1)
    env=dict(HOME=str(job),TMPDIR=str(job),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
             PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PATH=os.defpath,LC_ALL='C.UTF-8')
    code="""import sys
if sys.version_info < (3,11):
    import tomli
    sys.modules['tomllib']=tomli
sys.path.insert(0,sys.argv[1])
import pytest
sys.exit(pytest.main(sys.argv[2:]))
"""
    args=[sys.executable,'-IB','-c',code,str(folder),'-p','no:cacheprovider','-q','--tb=short',
          TEST,'-k','close or gripper or release or squeeze or ramp']
    with (job/'upstream.log').open('xb') as f:
        result=subprocess.run(args,cwd=folder,env=env,stdout=f,stderr=subprocess.STDOUT)
    raw=(job/'upstream.log').read_bytes()
    report=dict(upstream=UPSTREAM,files_verified=len(files),pins=PINS,exit=result.returncode,
                selected=args[-1],python=sys.version,log_sha256=sha256(raw).hexdigest(),
                last=raw.decode(errors='replace').strip().splitlines()[-1:],
                scope='Unmodified ORA fake plant, no platform or robot. tomli for Python 3.10.')
    print(json.dumps(report,indent=1))
    return result.returncode


if __name__=='__main__':
    sys.exit(run(Path(sys.argv[1]),Path(os.environ['R04_OUTPUT'])))
