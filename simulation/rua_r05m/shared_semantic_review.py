"""Run fixed shared semantic tests with existing Monitor originals; no inference."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main(cache):
    ref='b8c1e9762f316d5fd19268d4bdff85bca13445e0'
    out=Path(os.environ['R04_OUTPUT'])
    overlay=out/'fixed'
    package=overlay/'rua_r05m'
    package.mkdir(parents=True)
    local=Path(__file__).resolve().parent
    (package/'__init__.py').write_text('__path__.append('+repr(str(local))+')\n')
    hashes={}
    for name in ('semantic_view.py','semantic_view_test.py','guard_feedback.py',
                 'evidence.py','body_geometry.py','views_trial.py'):
        raw=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',
                                     ref+':simulation/rua_r05m/'+name])
        (package/name).write_bytes(raw)
        hashes[name]=hashlib.sha256(raw).hexdigest()
    argument_raw=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':simulation/r04a_arguments.py'])
    (overlay/'r04a_arguments.py').write_bytes(argument_raw)
    hashes['r04a_arguments.py']=hashlib.sha256(argument_raw).hexdigest()
    code='''import json,os,socket,unittest
from pathlib import Path
import mujoco
def forbidden(*a,**kw):raise AssertionError('unexpected physics or network')
mujoco.mj_step=forbidden
socket.socket.connect=forbidden
import rua_r05m.semantic_view_test as tests
import rua_r05m.semantic_view as impl
import rua_r05m.guard_feedback as guard
root=Path(os.environ['R04_OUTPUT'])/'fixed'
for m in (tests,impl,guard):assert Path(m.__file__).is_relative_to(root)
suite=unittest.defaultTestLoader.loadTestsFromModule(tests)
result=unittest.TextTestRunner(verbosity=2).run(suite)
Path(os.environ['R04_OUTPUT'],'test-result.json').write_text(json.dumps(dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),shared_files={m.__name__:m.__file__ for m in(tests,impl,guard)}),indent=2))
if not result.wasSuccessful():raise SystemExit(1)
'''
    env=dict(os.environ,PYTHONPATH=str(overlay)+os.pathsep+os.environ['PYTHONPATH'])
    result=subprocess.run([sys.executable,'-c',code],env=env)
    report=dict(contributor='Monitor',fixed=ref,shared_sha256=hashes,
                result=json.loads((out/'test-result.json').read_text()),
                exit_code=result.returncode,model_calls=0,physics_steps=0,
                fixture='/home/yjd/evorua-r05-monitor/simulation/runs/207df9a8a9de4dc7b9dff50306c9176c',
                scope='Exact shared selected files and original shared test module with existing Monitor '
                'fixture. Other imports explicitly fall back to Monitor dependency tree; not full shared '
                'closure or shared runtime end-to-end. Service transport synthetic as in original tests; '
                'real network and mj_step trapped. Missing fixture failures can be distinguished from '
                'code failure; no actual SAM inference, robot initialization, autonomous benefit or production claim.')
    (out/'audit.json').write_text(json.dumps(report,indent=2))
    if result.returncode:raise SystemExit(result.returncode)
    print('fixed shared semantic tests with original fixture passed; limited dependency scope explicit')


if __name__=='__main__':main(sys.argv[1])
