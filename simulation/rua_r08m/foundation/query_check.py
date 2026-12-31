"""Counterexample E7. In a new development body, perform read-only checks only."""
from copy import deepcopy
from pathlib import Path
import json
import os
import sys

import numpy as np
from jsonschema.exceptions import ValidationError
from r04a_arguments import NotStarted
from backend import put
from .pilot import Pilot
from .signals import observable
from .upstream import sha


def read(f):
    return json.loads(f.read_bytes())


def must_reject(f):
    try:
        f()
    except (NotStarted,ValidationError) as err:
        return type(err).__name__
    raise AssertionError('expected refusal')


def main(origin):
    pilot=Pilot(task='Developer query control',semantic_port=0)
    cfg,api,_,_=pilot.setup()
    s=pilot.sim_class(cfg)
    pilot.started(s)
    ev=dict(observations=[],search=[],calls=[])
    try:
        tools=pilot.tools_for(s,api)
        old=read(origin/'4.request.json')['tools']
        for w in pilot.writes:
            schema=lambda ts:next(x for x in ts if x['function']['name']==w)
            assert schema(tools)==schema(old),w
        f=origin/'4.response.json'
        c,=read(f)['choices'][0]['message']['tool_calls']
        assert c['function']['name']=='check_motion'
        a=json.loads(c['function']['arguments'])
        assert 'assessment' not in a and read(origin/'config.json')==cfg
        h=read(origin/'5.request.json')['messages']
        refusal=next(json.loads(m['content']) for m in h if m.get('tool_call_id')==c['id'])
        assert refusal['status']=='not_started' and refusal['issues'][0]['rule']=='required'
        ref=read(origin/(a['snapshot_id']+'.json'))
        snap=pilot.call(s,'get_robot_snapshot',{},ev)
        live=s.get_robot_state()
        assert live['joint_state']==ref['joint_state'] and live['sim_time']==ref['sim_time']
        assert snap['operation_number']==0 and s.snap!=a['snapshot_id']
        x=s.d.qpos.copy()
        u=s.d.ctrl.copy()
        t=s.d.time
        def check(d):
            pilot.validate_arguments(s,'check_motion',d,tools)
            return observable(pilot.call(s,'check_motion',d,ev))
        stale=check(a)
        assert not stale['executed'] and not stale.get('snapshot_valid_for_dispatch')
        b=dict(a,snapshot_id=s.snap)
        result=check(b)
        assert result.get('executed') is False
        bad=[{k:v for k,v in b.items() if k!='frame'},dict(b,translation_m=[0]),
             dict(b,assessment={}),dict(b,gripper_command='close'),dict(b,arm='left'),
             dict(b,frame='world'),dict(b,action='gripper'),dict(b,translation_m=[1,2,float('nan')])]
        negatives=[must_reject(lambda:pilot.validate_arguments(s,'check_motion',q,tools)) for q in bad]
        assert must_reject(lambda:pilot.validate_arguments(s,'execute_robot_action',b,tools))
        assert must_reject(lambda:s.solve(b))
        # Original fully assessed call stays legal. No default stance inserted by the runtime.
        for delta in [b['translation_m'],[0,0,0],[1.2,0,0]]:
            old_call=dict(b,translation_m=delta,assessment=dict(holding_state='empty',reason='developer_control'))
            left=check(old_call)
            right=check(dict(b,translation_m=delta))
            for k in ('goal_tcp','error','feasible','executed','nominal_base'):
                assert left.get(k)==right.get(k)
        assert not s.ops and not s.plans and not s.locked and s.snap==snap['snapshot_id']
        assert t==s.d.time and np.array_equal(x,s.d.qpos) and np.array_equal(u,s.d.ctrl)
        print('rejected then geometric',result.get('error') or result['feasible'],s.run.name)
        put(Path(os.environ['R04_OUTPUT'])/'trial.json',dict(
            run=s.run.name,baseline=origin.name,source=sha(f),original=a,prior=refusal,
            reproduced=result,invalid=negatives,read_only=True,writes_unchanged=sorted(pilot.writes),
            advanced_after_init=0,query_carries_no_assessment=True,
            stale_dispatch_valid=stale.get('snapshot_valid_for_dispatch')))
    finally:
        s.close()


if __name__=='__main__':
    main(Path(sys.argv[1]))
