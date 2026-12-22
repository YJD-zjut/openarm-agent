"""Real SAM3 bridge on native initialized RGB-D; zero action requests."""
import json
import os
from pathlib import Path
import sys
import time
import subprocess
import numpy as np
from rua_r05m.new_task import NewTask
from rua_r05m.semantic_view import SemanticView


def main():
    policy=SemanticView('ordinary',semantic_port=int(sys.argv[1]))
    # Readiness belongs to this dedicated new service, never a replay of a
    # prior unknown request. A connection failure is not readiness evidence.
    while True:
        try:
            code,health=policy.semantic.call('GET','/')
            if code==200 and health['alive'] and health['worker']['profile']=='sam3-existing-rgb':break
        except OSError:
            # A dead startup must not become an endless readiness wait. SSH
            # transport failure alone is not evidence the remote job ended.
            status=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none',
                '-o','ConnectTimeout=5','evorua',
                'test ! -f /data/vla/YJD_rua/experiments-lite/R05M-M01-SAM04/exit'],capture_output=True)
            if status.returncode==1:raise RuntimeError('Dedicated SAM startup already terminal')
        time.sleep(2)
    fixture=NewTask()
    config,_,_,_=fixture.setup()
    sim=fixture.sim_class(config)
    fixture.started(sim)
    try:
        snapshot=sim.get_robot_snapshot()
        sid=snapshot['snapshot_id']
        before=(float(sim.d.time),sim.d.qpos.copy(),sim.d.ctrl.copy(),len(sim.ops),sim.snap,sim.locked)
        results=[]
        for description in ['blue cube','banana']:
            result=policy.call(sim,'segment_view',dict(snapshot_id=sid,camera='d415',description=description),None)
            assert result['source']['snapshot_id']==sid
            assert result['physical_identity'] is None and result['physical_carrying'] is None
            assert not result['grasp_authorized'] and not result['new_capture']
            results.append(result)
        assert before[0]==sim.d.time and np.array_equal(before[1],sim.d.qpos)and np.array_equal(before[2],sim.d.ctrl)
        assert before[3:]==(len(sim.ops),sim.snap,sim.locked)
        result=dict(run_id=sim.run.name,sim_s=float(sim.d.time),results=results,
            original_native_body=True,action_requests=0,vlm_requests=0,sam_requests=2,
            scope='Original450 initialization substeps, unchanged native dynamics after query. Real SAM3 outputs and visible geometry, not an autonomous Agent choice, contact success or production adoption.')
        Path(os.environ['R04_OUTPUT'],'native.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(dict(run_id=sim.run.name,query_counts=[len(r['instances'])for r in results],sam_requests=2,action_requests=0)),flush=True)
    finally:sim.close()


if __name__=='__main__':main()
