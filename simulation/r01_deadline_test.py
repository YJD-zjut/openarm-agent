"""No simulator. Exercise initial wait, movement and observation."""
from pathlib import Path
from types import SimpleNamespace
import sys
import subprocess
import tempfile
import time
from r01_deadline import TimedWitness

stub = """
import sys,time
case=sys.argv[1]
sys.stdin.readline()
if case=='partial':print('READY 0',end='',flush=True)
if case=='wrong':print('READY 1',flush=True)
if case=='old':print('READY 0',flush=True)
if case=='late':
    time.sleep(.5)
    print('READY 0',flush=True)
if case=='noise':
    for _ in range(50):
        print('working',flush=True)
        time.sleep(.02)
time.sleep(4)
"""
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for case in ('hung','partial','wrong','old','late','noise'):
        arm=TimedWitness.__new__(TimedWitness)
        arm.run=root
        arm.wait_seconds=.25
        arm.i=1 if case=='old' else 0
        arm.locked=False
        arm.d=SimpleNamespace()
        with subprocess.Popen([sys.executable,'-c',stub,case],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True) as child:
            arm.p=child
            start=time.monotonic()
            try:
                arm.frame(None)
                raise AssertionError(case)
            except (TimeoutError,ValueError) as exc:
                print(case,type(exc).__name__,round(time.monotonic()-start,3))
            assert arm.locked and arm.quarantined and child.poll() is not None
            try:
                arm.frame(None)
                raise AssertionError('reused')
            except RuntimeError as exc:
                assert str(exc)=='quarantined'
    from r01_process_test import check
    for case in ('valid','truncated','missing'):
        check(root/case,Path(sys.argv[1]),TimedWitness)
    from r01_deadline import TimedSession as Session
    for operation in ('move','observe'):
        arm=TimedWitness.__new__(TimedWitness)
        arm.run=root/operation
        arm.run.mkdir()
        arm.wait_seconds=.25
        arm.i=0
        arm.locked=False
        arm.d=SimpleNamespace()
        (arm.run/'0.npz').write_bytes((Path(sys.argv[1])/'0.npz').read_bytes())
        script="import sys,time;sys.stdin.readline();print('READY 0',flush=True);sys.stdin.readline();time.sleep(4)"
        with subprocess.Popen([sys.executable,'-c',script],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True) as child:
            arm.p=child
            session=Session(arm,'test','deterministic')
            args={} if operation=='observe' else dict(frame='current_tcp',xyz_m=[.02,0,0],yaw_world_rad=0)
            result=session.call('probe',operation,args,session.current()['id'])
            assert result['status']=='unknown' and arm.quarantined and session.unknown
            assert session.call('retry',operation,args,session.current()['id'])['status']=='unknown'
            assert arm.i==1
            session.close()
            print(operation,'timeout unknown, isolated, retry rejected')
