"""Native read-only query feedback parity, including true local IK rejection."""
import copy
import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
from rua_r05m.simple_framework import SimpleFramework
from rua_r05m.evidence import EvidenceView
from rua_r05m.guard_feedback import GuardFeedback


def main():
    policy=SimpleFramework(semantic_port=19150)
    cfg,tools,prompt,budget=policy.setup()
    sim=policy.sim_class(cfg)
    policy.started(sim)
    try:
        sim.get_robot_snapshot()
        before=dict(time=float(sim.d.time),qpos=sim.d.qpos.copy(),
                    qvel=sim.d.qvel.copy(),ctrl=sim.d.ctrl.copy(),
                    ops=copy.deepcopy(sim.ops),snap=sim.snap,locked=sim.locked,
                    allowed=sim.planner.allowed,payload=sim.planner.payload,
                    support=sim.planner.support)
        base=dict(action='move_relative',frame='base',snapshot_id=sim.snap,
                  translation_m=[0.,0.,0.],rotation_vector_rad=[0.,0.,0.],
                  assessment=dict(holding_state='unknown',reason='read-only independent native query'))
        cases=[('identity',base),('far_query',dict(base,translation_m=[100.,0.,0.])),
               ('wrong_snapshot',dict(base,snapshot_id='wrong-native-snapshot'))]
        rows=[]
        for label,args in cases:
            try:
                old=EvidenceView('ordinary').call(sim,'check_motion',args,None)
            except ValueError as exc:
                old=dict(error=str(exc)[:220])
            result=GuardFeedback('ordinary').call(sim,'check_motion',args,None)
            assert 'execution_guard_state' not in result
            raw={k:v for k,v in result.items() if k not in
                 {'collision_scope','query_failure_scope','execution_guard_state'}}
            assert raw==old,(label,old,result)
            assert result['collision_scope']['run_id']==sim.run.name
            if label in ('identity','wrong_snapshot'):
                # The inherited read-only query uses the current encoder
                # state; its snapshot argument is not an execution binding.
                # Preserve that behavior rather than inventing a new gate.
                assert result.get('feasible') is True
                assert result['collision_scope']['dispatch_authorization'] is None
            else:
                assert result.get('error')
                scope=result['query_failure_scope']
                assert scope['global_physical_feasibility'] is None
                assert scope['dispatch_authorization'] is None
                if label=='far_query':
                    assert old['error']=='ik_unreachable'
                    assert scope['stage']=='local_ik_search' and scope['collision_path_checked'] is False
            for name in ('qpos','qvel','ctrl'):assert np.array_equal(getattr(sim.d,name),before[name])
            assert float(sim.d.time)==before['time'] and sim.ops==before['ops']
            assert sim.snap==before['snap'] and sim.locked==before['locked']
            assert sim.planner.allowed==before['allowed'] and sim.planner.payload==before['payload']
            assert sim.planner.support==before['support']
            rows.append(dict(case=label,args=args,baseline=old,candidate=result))
        for tool in ('execute_robot_action','execute_grasp_attempt','execute_pose'):
            with patch.object(EvidenceView,'call',side_effect=ValueError('independent-write-refusal')):
                try:GuardFeedback('ordinary').call(sim,tool,{},None)
                except ValueError as exc:assert str(exc)=='independent-write-refusal'
                else:raise AssertionError('write exception swallowed')
        data=dict(contributor='Monitor',run=sim.run.name,cases=rows,
                  tool_names=[t['function']['name'] for t in tools],
                  original_error_and_feasible_fields_unchanged=True,
                  actual_state_and_guard_unchanged=True,model_calls=0,
                  task_actions=0,scope='Original native read-only validation/planning calls. '
                  'Inherited query accepts the unused caller snapshot argument; current encoder source '
                  'and no dispatch authorization remain distinct. Synthetic write-error propagation separately checked. '
                  'No dispatch, no new integration after initialization, no global '
                  'reachability/collision guarantee, no model comprehension or autonomous benefit claim. '
                  'Original frozen A16 untouched.')
        Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(data,indent=2))
        print('native query results preserved, failure scopes explicit, state/guards unchanged')
    finally:
        sim.close()


if __name__=='__main__':main()
