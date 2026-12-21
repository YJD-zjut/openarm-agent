"""New deterministic interface/physics witness; zero model calls, not autonomy.

Reuses E05/A14's declared view index for a mechanical positive control. All
contact, ownership and motion checks remain in the existing backend.
"""
from copy import deepcopy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from backend import put
from r04a_arguments import NotStarted
from r04a_open import Recovery
from evaluate import evaluate
from rua_e.tasks import grade


def main(tag):
    if tag != 'R04A-S01-W01':
        raise ValueError('unregistered diagnostic ID')
    job = Path('runs/r04a-jobs') / tag
    job.mkdir(parents=True, exist_ok=False)
    lock = Path('runs/g2-jobs/writer.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    start = time.monotonic()
    s = None
    put(job/'start.json',dict(pid=os.getpid(),code=subprocess.check_output(
        ['git','rev-parse','HEAD'],text=True).strip(),source='deterministic protocol',
        task='E05 hold then -5mm Base X',model_requests=0))
    ledger=[]
    try:
        policy=Recovery('E05','hold',False)
        cfg,tools,task,_=policy.setup()
        s=policy.sim_class(cfg)
        policy.started(s)
        put(job/'run.json',dict(run=str(s.run.resolve()),task=task))
        ev=dict(calls=[],observations=[],search=[])
        def state():
            return dict(time_s=float(s.d.time),operations=len(s.ops),
                        qpos=hashlib.sha256(s.d.qpos.tobytes()).hexdigest(),
                        ctrl=hashlib.sha256(s.d.ctrl.tobytes()).hexdigest())
        def call(name,args):
            before=state()
            try:
                api=policy.tools_for(s,tools)
                policy.validate_arguments(s,name,args,api)
            except NotStarted as error:
                result=error.feedback
                assert state()==before
            else:
                result=policy.call(s,name,deepcopy(args),ev)
            ledger.append(dict(tool=name,args=deepcopy(args),before=before,after=state(),result=result))
            put(job/'calls.json',ledger)
            return result
        call('get_robot_snapshot',{})
        bad=dict(action='gripper',arm='right',gripper_command='close',snapshot_id=s.snap,
                 assessment=dict(holding_state='empty',reason='synthetic missing-field probe',ready_to_close=True))
        assert call('execute_robot_action',bad)['status']=='not_started'
        # Mechanical positive, inherited E05/A14 view index. Not an agent decision.
        preview=call('prepare_grasp_preview',dict(snapshot_id=s.snap,view='d415',index=1))
        receipt=call('execute_grasp_attempt',dict(preview_id=preview['options'][0]['preview_id'],after_operation=0))
        if receipt.get('halted') or receipt.get('status')!='completed':
            raise RuntimeError('controlled pickup did not complete; no automatic retry')
        move=dict(action='move_relative',arm='right',frame='base',translation_m=[-.005,0,0],
                  rotation_vector_rad=[0,0,0],assessment=dict(holding_state='holding',reason='controlled bounded carry'))
        assert call('execute_robot_action',move)['status']=='not_started'
        # A separately submitted valid request, not an executor-filled identity.
        receipt=call('execute_robot_action',dict(move,after_operation=len(s.ops)))
        if receipt.get('halted') or receipt.get('status')!='completed':
            raise RuntimeError('controlled carry did not complete; no automatic retry')
        call('get_robot_snapshot',{})
        put(job/'status.json',dict(status='completed',model_requests=0,operations=len(s.ops)))
    except Exception as error:
        put(job/'status.json',dict(status='failed',error_type=type(error).__name__,error=str(error),
                                  model_requests=0))
        raise
    finally:
        if s is not None:
            s.close()
        put(job/'end.json',dict(wall_s=time.monotonic()-start,model_requests=0))
    report=evaluate(s.run)
    result=grade('E05','hold',cfg,report)
    put(job/'physical.json',result)
    manifest={str(p.relative_to(job)):hashlib.sha256(p.read_bytes()).hexdigest()
              for p in job.rglob('*') if p.is_file()}
    put(job/'files.json',manifest)
    print(tag, s.run.name, result['physical'], flush=True)


if __name__=='__main__': main(sys.argv[1])
