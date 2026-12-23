"""Fixed shared entry import/native query, only original initialization then read-only."""
import hashlib,json,os,sys
from pathlib import Path
import numpy as np

def main(root):
    root=Path(root);manifest=json.loads((root/'manifest.json').read_text());repo=Path(__file__).parents[2]
    assert hashlib.sha256((root/'entry.py').read_bytes()).hexdigest()==manifest['entry_sha256']
    for row in manifest['shared_files']:assert hashlib.sha256((repo/row['path']).read_bytes()).hexdigest()==row['sha256']
    ns={'__name__':'monitor_fixed_shared_entry','__file__':str(root/'entry.py')}
    exec(compile((root/'entry.py').read_text(),str(root/'entry.py'),'exec'),ns)
    candidate=ns['BodyTask'](semantic_port=0)
    from rua_r05m.semantic_bar_trial import BarTask
    original=BarTask(semantic_port=0);a=original.setup();b=candidate.setup()
    assert a[0]==b[0] and a[2:]==b[2:] and b[1][:-1]==a[1] and b[1][-1]['function']['name']=='body_geometry'
    sim=candidate.sim_class(b[0]);candidate.started(sim)
    try:
        sim.get_robot_snapshot()
        before=(float(sim.d.time),sim.d.qpos.copy(),sim.d.qvel.copy(),sim.d.ctrl.copy(),len(sim.ops),sim.snap,sim.locked,sim.planner.allowed,sim.planner.payload)
        result=candidate.call(sim,'body_geometry',{},None)
        assert result['run_id']==sim.run.name and result['sim_s']==sim.d.time and result['operation_number']==len(sim.ops)
        assert result['executed'] is False and result['dispatch_authorization'] is None
        try:candidate.call(sim,'body_geometry',{'slide_m':0},None)
        except ValueError:pass
        else:raise AssertionError('control argument accepted')
        assert before[0]==sim.d.time and before[4:]==(len(sim.ops),sim.snap,sim.locked,sim.planner.allowed,sim.planner.payload)
        for i,key in enumerate(['qpos','qvel','ctrl'],1):assert np.array_equal(before[i],getattr(sim.d,key))
        out=dict(contributor='Monitor',fixed_shared=manifest['fixed'],entry_sha256=manifest['entry_sha256'],shared_files=manifest['shared_files'],run=sim.run.name,initialization_sim_s=before[0],result=result,task_schema_budget_preserved=True,read_state_unchanged=True,control_argument_refused=True,vlm_calls=0,sam_calls=0,task_actions=0,scope='Actual fixed shared BodyTask source imported using 19 byte-identical shared files and existing local dependencies; native original initialization only, no model/strategy transfer or Panda integration claim.')
        Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('fixed shared entry native readonly check passed',sim.run.name)
    finally:sim.close()

if __name__=='__main__':main(sys.argv[1])
