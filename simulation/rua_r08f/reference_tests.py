"""F251. Selected unmodified, upstream simulation-free tests in an offline worker."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

PINS={
    'PyRUA-Lean':'7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8',
    'StreamRUA':'0517c9a4a098bd87284d864e812e0c0776baad15',
}
TESTS={
    'PyRUA-Lean':['test_skydive_duplex.py','-k',
        'splitter or streaming_xml_parser or partial_closed or truncated_cell or think_block or committed_text or duplex_runtime_'],
    'StreamRUA':['test_commands.py','test_brain_streaming.py','test_evidence_and_gate.py',
                 'test_dual_lane_and_override.py']
}


def run(root,name):
    path=root/name
    def git(*args):
        return subprocess.check_output(['git',*args],cwd=path,text=True).strip()
    if git('rev-parse','HEAD')!=PINS[name] or git('status','--porcelain'):
        raise ValueError('unexpected checkout')
    d=Path(os.environ['R04_OUTPUT'])/name
    d.mkdir()
    modules=[str(path/'src'),str(Path(os.environ['OPENARM_SIM_ROOT'])/'v19a/http')]
    modules.extend(k for k in os.environ['PYTHONPATH'].split(':') if k.startswith('/') and k.endswith('site-packages'))
    env=dict(PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',
             PYTHONPATH=os.pathsep.join(modules),HOME=str(d),TMPDIR=str(d),LANG='C.UTF-8',
             PATH='/usr/bin:/bin',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    files=[str(path/'tests'/v) if v.endswith('.py') else v for v in TESTS[name]]
    deps=subprocess.check_output([sys.executable,'-B','-c',
          'from importlib.metadata import version;print([version(k) for k in ("numpy","pillow","pyyaml","pytest","httpx")])'],
          cwd=d,env=env,text=True)
    cmd=[sys.executable,'-B','-m','pytest','-v','--tb=short','-p','no:cacheprovider',
          '--disable-warnings','--basetemp='+str(d/'work'),*files]
    result=subprocess.run(cmd,cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          text=True,timeout=90)
    with (d/'tests.log').open('x') as f:
        f.write(result.stdout)
    lines=result.stdout.splitlines()
    return dict(revision=PINS[name],files={v:sha256((path/'tests'/v).read_bytes()).hexdigest()
        for v in TESTS[name] if v.endswith('.py')},selectors=TESTS[name],python=sys.version,
        numpy_pillow_yaml_pytest_httpx=deps.strip(),exit=result.returncode,
        summary=lines[-1],outcomes=[l[l.index('test_'):] for l in lines if 'test_' in l and
                                   (' PASSED' in l or ' FAILED' in l or ' SKIPPED' in l)])


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    print(json.dumps({n:run(root,n) for n in PINS},indent=1))
