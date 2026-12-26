"""Reproducible R06/R05 regression entry point.
Uses the checked-in project simulation environment when available and fails clearly
instead of treating a wrong interpreter as a production failure.
"""
from __future__ import annotations
import argparse, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SITE = Path('/home/yjd/openarm_agent/sim_ws/offline18f/accept/releases/0afd37c8050964c476a59a81244d0ddec2df7a28/env/lib/python3.10/site-packages')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--suite', choices=('r06','r05','both'), default='r06')
    p.add_argument('--site-packages', type=Path, default=DEFAULT_SITE)
    a=p.parse_args()
    missing=[x for x in ('mujoco','numpy','PIL','cv2') if not (a.site_packages/x).exists()]
    if missing:
        raise SystemExit(f'Incomplete simulation dependency directory: {missing}. Refusing to report a code failure.')
    env=os.environ.copy(); env['PYTHONPATH']=f'{a.site_packages}:{ROOT}:{ROOT.parent}'; env['PYTHONWARNINGS']='default'
    suites=[] if a.suite=='both' else [a.suite]
    if a.suite=='both': suites=['r06','r05']
    for suite in suites:
        cmd=[sys.executable,'-m','unittest','discover','-s',f'rua_{suite}','-p','test_*.py','-q']
        if suite=='r05':
            # This fixture is tracked but omitted by the sparse checkout. Restore only
            # for the run and put it back under skip-worktree afterwards.
            fixture=ROOT/f'rua_{suite}/results/D143/r05-frame-225.npz'
            if not fixture.exists():
                subprocess.run(['git','show',f'HEAD:simulation/{fixture.relative_to(ROOT)}'],cwd=ROOT,stdout=fixture.open('wb'),check=True)
                subprocess.run(['git','update-index','--skip-worktree',str(fixture.relative_to(ROOT))],cwd=ROOT,check=True)
        print(f'[{suite}] $ {" ".join(cmd)}',flush=True)
        subprocess.run(cmd,cwd=ROOT,env=env,check=True)
    print('REGRESSION PASS', flush=True)

if __name__=='__main__': main()
