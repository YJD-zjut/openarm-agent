"""Only observed robot states and the actor's own submitted targets. No dispatch."""
from pathlib import Path
import json
import os
import sys
from time import monotonic_ns
import numpy as np
from backend import target
from plan import Planner, mj, fk
from .effects import read
from .free_sweep import default_body


def study(root,boundary):
    wall=monotonic_ns()
    path=root/f'{boundary}.request.json'
    q=read(path)
    measurements={}
    commands={}
    tests=[]
    for msg in q['messages']:
        for call in msg.get('tool_calls',[]):
            commands[call['id']]=call['function']
        if msg['role']!='tool':
            continue
        call=commands[msg['tool_call_id']]
        args=json.loads(call['arguments'])
        reply=json.loads(msg['content'])
        if call['name']=='get_robot_snapshot' and reply.get('snapshot_id'):
            sid=reply['snapshot_id']
            exposure=read(root/(sid+'.json'))
            assert exposure['run_id']==root.name
            assert exposure['operation_number']==reply['operation_number']
            measurements[sid]=exposure,reply
        if (call['name']!='execute_robot_action' or args.get('action')!='move_relative'
                or reply.get('reason')!='ik_unreachable' or reply.get('partial')):
            continue
        sid=args.get('snapshot_id')
        if sid not in measurements:
            continue
        frame,view=measurements[sid]
        assert not reply['stages'] and reply['observation_before']==sid
        assert frame['joint_state']==reply['execution_guard_state']['body_measurement']['joint_state']
        assert frame['sim_time']==reply['body_measurement']['sim_time']
        m=default_body()
        d=mj.MjData(m)
        d.qpos[:]=frame['joint_state']['position']
        mj.mj_forward(m,d)
        start=fk(d)
        assert np.allclose(start,frame['tcp_pose']['T_base_tcp'],atol=1e-9,rtol=0)
        T=target(start,args)
        g=view.get('placement_geometry')
        margin=None
        if g:
            need=np.linalg.norm(T[:3,3]+T[:3,:3]@g['wrist_axis_point_in_tcp']-g['shoulder_axis_point'])
            margin=1000*(g['shoulder_to_wrist_upper_bound']-need)
        # No new candidate budget in the planner. Compare only starts from
        # distinct postures that were actually seen up to this decision.
        seen=set()
        results=[]
        for k,(state,_) in reversed(measurements.items()):
            seed=state['joint_state']['position'][9:16]
            if tuple(seed) in seen:
                continue
            seen.add(tuple(seed))
            solver=Planner(m)
            t=monotonic_ns()
            endpoint=solver.ik(T,np.asarray(seed))
            seconds=(monotonic_ns()-t)*1e-9
            results.append(dict(source=k,seed_rad=seed,endpoint=endpoint.tolist() if endpoint is not None else None,elapsed_s=seconds))
        tests.append(dict(op=reply['attempt_id'],sid=sid,frame=args['frame'],
                          translation_m=args['translation_m'],rotation_rad=args['rotation_vector_rad'],
                          goal=T.tolist(),base_delta_m=(T[:3,3]-start[:3,3]).tolist(),
                          shoulder_wrist_margin_mm=margin,seeds=results))
    return dict(run=root.name,through=boundary,targets=tests,wall_s=(monotonic_ns()-wall)*1e-9,
                scope='Endpoint only, no scene or path. Negative margin excludes exact pose for this hinge-chain model. Positive margin does not establish feasibility. No score change.')


if __name__=='__main__':
    data=study(Path(sys.argv[1]),int(sys.argv[2]))
    Path(os.environ['R04_OUTPUT'],'geometry.json').write_text(json.dumps(data,allow_nan=False,indent=2))
    for item in data['targets']:
        print(item['translation_m'],np.round(item['base_delta_m'],5),item['shoulder_wrist_margin_mm'],[bool(x['endpoint']) for x in item['seeds']])
