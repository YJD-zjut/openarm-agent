"""Separate synthetic worker. No dynamics, network, evaluator or live cameras."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from r01_bound_run import Witness
from r01_offline_chain import Replay
from r01_session import Session


def worker(root, source):
    replay = Replay(root, source)
    for index, line in enumerate(sys.stdin):
        request = json.loads(line)
        if request is not None:
            (execution, revision), center, cmd = request
            assert revision == replay.audit_revision and center is None and cmd == {'grip': 1}
            proof = replay.dispatch_checked(execution, cmd, 10)
            replay.data['boundary'] = json.dumps(proof)
            journal = replay.scope.journal
            if root.name == 'truncated':
                journal.write_bytes(journal.read_bytes()[:-1])
            if root.name == 'missing':
                journal.rename(root/'withheld')
        np.savez_compressed(root/f'{index}.npz', **replay.data)
        print('READY', index, flush=True)


def check(root, source, backend=Witness):
    root.mkdir()
    arm = backend.__new__(backend)
    arm.run, arm.i, arm.locked = root, 0, False
    arm.d = SimpleNamespace()
    with subprocess.Popen([sys.executable, __file__, str(root), str(source), 'worker'],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
        arm.p = child
        session = Session(arm,'offline','deterministic')
        try:
            def close(call_id):
                return session.call(call_id,'gripper',{'command':'close'},session.current()['id'])
            result = close('one')
            if root.name == 'valid':
                assert result['status']=='motion_completed' and result['steps']==22
                assert (root/'control/audit.jsonl').read_bytes()==(root/'mirror.jsonl').read_bytes()
            else:
                assert result['status']=='unknown' and session.log.locked
                assert close('retry')['status']=='unknown'
            assert arm.i==2
            print(root.name,os.getpid(),child.pid,result['status'],session.log.locked,flush=True)
        finally:
            session.close()
            child.stdin.close()
            assert child.wait(timeout=10)==0


if __name__=='__main__':
    root,source = map(Path,sys.argv[1:3])
    if len(sys.argv)==4:
        worker(root,source)
    else:
        for case in ('valid','truncated','missing'):
            check(root/case,source)
