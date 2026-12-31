"""Development-only. New isolated body, known E5 prefix. No imports into actor runtime."""
import json
from pathlib import Path
from time import monotonic_ns
import os
import sys
import numpy as np
from jsonschema import validate
from backend import put
from rua_r08m.west import Historical
from rua_r08m.effects import effects
from .path import RouteAPI, Routed
from .upstream import library, sha


class Body(Routed,Historical.sim_class):
    pass


class Test(RouteAPI,Historical):
    sim_class = Body


def run(root,index,cls=Test, *, instrument=None):
    assert root.name=='88e0119aa70e485090218be3a3aa1532' and index in (9,11)
    out = Path(os.environ['R04_OUTPUT'])
    actors = json.loads((root/'events.json').read_bytes())['calls']
    ops = json.loads((root/'operations.json').read_bytes())
    assert all(r['status'] in ('completed','stopped') and not r['halted']
               and not r.get('execution_unknown') for r in ops)
    assert all(o['reason']=='planned collision' and not o['partial'] for o in [ops[8],ops[10]])
    policy = cls(task='developer isolated regression',semantic_port=0)
    cfg, api, _, _ = policy.setup()
    assert cfg==json.loads((root/'config.json').read_bytes())
    s = policy.sim_class(cfg)
    print('new isolated instance',s.run.name,flush=True)
    policy.started(s)
    ev = dict(observations=[],search=[],calls=[])
    put(out/'origin.json',dict(source=root.name,ops_sha=sha(root/'operations.json'),
         requested_operation=index,run=s.run.name,actor='developer',online_model=False))
    def call(n,a):
        tools = policy.tools_for(s,api)
        policy.validate_arguments(s,n,a,tools)
        schema,=[t['function']['parameters'] for t in tools if t['function']['name']==n]
        validate(a,schema)
        t = monotonic_ns()
        try:
            v = policy.call(s,n,a,ev)
        except ValueError as e:
            if n!='prepare_grasp_preview':
                raise
            v = dict(error=str(e))
        ev['calls'].append(dict(tool=n,args=a,result=v,start_ns=t,returned_ns=monotonic_ns()))
        print(n,v.get('status'),v.get('reason') or v.get('error'),s.d.time,flush=True)
        if s.locked or policy.unknown(v):
            raise RuntimeError('isolated')
        return v
    try:
        if instrument:
            instrument(policy,s)
        # Only observations, search RNG calls and the eight fully identified operations.
        # No policy assistance and no old identity reused on this body.
        previews = {}
        tags = {}
        for c in actors:
            i=c['i']
            if i>54:
                break
            n,ref=c['tool'],c['result']
            if n not in ('get_robot_snapshot','prepare_grasp_preview') and not (
                    n in policy.writes and ref.get('attempt_id')):
                continue
            wire=json.loads((root/f'{i}.response.json').read_bytes())['choices'][0]['message']
            raw,=[f for f in wire['tool_calls'] if f['id']==c['id']]
            args=json.loads(raw['function']['arguments'])
            if 'patch_ref' in args:
                if ref.get('options') or ref.get('error') not in (
                        'unknown_patch_reference','height_or_visibility_out_of_envelope'):
                    raise RuntimeError('cannot reconstruct search')
                continue
            if 'snapshot_id' in args:
                args['snapshot_id']=tags[args['snapshot_id']]
            if 'preview_id' in args:
                args['preview_id']=previews[args['preview_id']]
            v=call(n,args)
            if n=='get_robot_snapshot':
                tags[ref['snapshot_id']]=v['snapshot_id']
            elif n=='prepare_grasp_preview':
                for a,b in zip(ref.get('options',[]),v.get('options',[]),strict=True):
                    previews[a['preview_id']]=b['preview_id']
            else:
                now,prior=s.ops[-1],ops[len(s.ops)-1]
                assert now['status']==prior['status'] and now.get('reason')==prior.get('reason')
                assert now['tool']==prior['tool'] and now['stages']==prior['stages']
                assert now['actual_after']['sim_time']==prior['actual_after']['sim_time']
                assert now['actual_after']['joint_state']==prior['actual_after']['joint_state']
        assert len(s.ops)==8 and s.planner.payload and not s.locked
        old=ops[index-1]
        assert old['actual_before']['sim_time']==s.d.time
        assert old['actual_before']['joint_state']==s.get_robot_state()['joint_state']
        # Check all recorded integration rows before the comparison. No
        # following reference states are copied into this episode.
        with np.load(root/'physics.npz') as data:
            for i,(t,q,v,u,_) in enumerate(s.trace):
                assert t==data['time'][i]
                for x,k in zip((q,v,u),('qpos','qvel','ctrl'),strict=True):
                    assert np.array_equal(x,data[k][i]),(i,k)
        print('matched original through',len(s.trace),flush=True)
        request=old['intent']
        try:
            s.solve({k:v for k,v in request.items() if k!='after_operation'})
        except ValueError as e:
            if str(e)!='planned collision':
                raise
        else:
            raise AssertionError('baseline did not reject')
        args={k:request[k] for k in ('frame','translation_m','rotation_vector_rad')}
        plan=call('plan_tcp_route',dict(snapshot_id=s.snap,**args))
        if not plan.get('route_found'):
            return 'unresolved'
        assert plan['trajectory']=='ompl_exact'
        got=call('execute_pose',dict(snapshot_id=s.snap,plan_id=plan['plan_id'],
                                    holding_state='holding',after_operation=len(s.ops)))
        return got['status']
    finally:
        put(out/'events.json',ev)
        s.close()
        put(out/'effects.json',effects(s.run))


if __name__=='__main__':
    library()
    print('result',run(Path(sys.argv[1]),int(sys.argv[2])))
