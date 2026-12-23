"""Independent static compiled-model/native query parity; no live Sim startup."""
import json
from pathlib import Path
from unittest.mock import patch
import numpy as np
import mujoco as mj
from model import make
from plan import Planner
from rua_r05m.simple_framework import SimpleFramework
from rua_r05m.evidence import EvidenceView
from rua_r05m.guard_feedback import GuardFeedback

policy=SimpleFramework(semantic_port=19999)
cfg=policy.setup()[0]
rows=[]
with patch.object(mj,'mj_step',side_effect=AssertionError('integration forbidden')),\
     patch('socket.socket.connect',side_effect=AssertionError('network forbidden')):
    # No constructor, settling, renderer, capture, policy.started or dispatch.
    sim=policy.sim_class.__new__(policy.sim_class)
    sim.m=make(cfg);sim.d=mj.MjData(sim.m)
    sim.d.qpos[:18]=cfg.get('q0',[0,0,0,1.57,0,0,0,.044,.044]*2)
    mj.mj_forward(sim.m,sim.d)
    sim.planner=Planner(sim.m)
    sim.ops=[];sim.cameras_by_id={};sim.snap=None;sim.locked=False
    sim.run=Path('static-I01-H11')
    before=[x.copy() for x in (sim.d.qpos,sim.d.qvel,sim.d.ctrl)]
    t=float(sim.d.time)
    base=dict(action='move_relative',frame='base',snapshot_id='uncaptured',
              translation_m=[0.,0.,0.],rotation_vector_rad=[0.,0.,0.],
              assessment=dict(holding_state='unknown',reason='static native query'))
    for name,args in [('identity',base),('far',dict(base,translation_m=[100.,0.,0.])),
                      ('other_reference',dict(base,snapshot_id='different'))]:
        try:old=EvidenceView('ordinary').call(sim,'check_motion',args,None)
        except ValueError as exc:old=dict(error=str(exc)[:220])
        new=GuardFeedback('ordinary').call(sim,'check_motion',args,None)
        raw={k:v for k,v in new.items() if k not in ('collision_scope','query_failure_scope')}
        assert raw==old,(name,raw,old)
        assert 'execution_guard_state' not in new
        assert sim.d.time==t and sim.ops==[] and sim.snap is None and not sim.locked
        assert all(np.array_equal(a,b)for a,b in zip(before,(sim.d.qpos,sim.d.qvel,sim.d.ctrl)))
        assert sim.planner.allowed is None and sim.planner.payload is None and not sim.planner.support
        rows.append(dict(case=name,baseline=old,candidate=new))
    assert rows[1]['baseline']['error']=='ik_unreachable'
    print(json.dumps(dict(contributor='Scientist',source='Monitor H11 cf751621',
        physics_steps=0,model_generations=0,live_sim_constructor=False,
        cases=rows,scope='Compiled static starting configuration, original query MRO and actual IK/collision check; '
            'not a settled physical state, new autonomy, planner benefit or global feasibility guarantee.'),indent=2))
