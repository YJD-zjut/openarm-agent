"""Use the invoking Panda interpreter. Never write the Git index."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def fixture():
    path = ROOT/'rua_r05/results/D143/r05-frame-225.npz'
    original = subprocess.check_output(
        ['git','show','HEAD:simulation/'+str(path.relative_to(ROOT))],cwd=ROOT)
    if path.exists():
        if path.read_bytes()!=original:
            raise SystemExit('D143 differs from HEAD, left untouched')
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:
        f.write(original)
    try:
        yield
    finally:
        if path.is_file() and not path.is_symlink() and path.read_bytes()==original:
            path.unlink()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--suite',choices=('r06','r05','both'),default='r06')
    parser.add_argument('--site-packages',type=Path,help='optional explicit dependency override')
    args=parser.parse_args()
    paths=[ROOT,ROOT.parent]
    if args.site_packages:
        paths.insert(0,args.site_packages.resolve(strict=True))
    env=dict(os.environ,PYTHONPATH=os.pathsep.join(map(str,paths)),PYTHONNOUSERSITE='1')
    def run(*args, quiet=False):
        result = subprocess.run([sys.executable,*args], cwd=ROOT, env=env,
                                text=True, capture_output=quiet)
        if quiet:
            if result.returncode:
                sys.stderr.write(result.stdout or '')
                sys.stderr.write(result.stderr or '')
            return result.returncode
        return result.returncode
    if run('-c','import sys, mujoco, numpy, PIL, cv2, scipy; print(sys.executable, sys.version.split()[0], mujoco.__version__, numpy.__version__, cv2.__version__, flush=True)'):
        raise SystemExit('Dependency check failed. Use the Panda benchmark interpreter.')
    def suite(name):
        # Some negative-control tests intentionally call argparse.error.  Keep
        # those diagnostics inside the passing subprocess, but surface all
        # output if the suite itself fails.
        rc=run('-m','unittest','discover','-s','rua_'+name,'-p','test_*.py','-q', quiet=True)
        if rc: raise SystemExit(rc)
        print(f'{name} regression passed', flush=True)
    if args.suite!='r05':suite('r06')
    if args.suite!='r06':
        with fixture():suite('r05')


if __name__=='__main__':main()
