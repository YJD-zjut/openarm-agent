"""Scientist static review of Monitor H14/H15. Does not reproduce grasp dynamics."""
import contextlib, io, json, runpy
from pathlib import Path
from unittest.mock import patch
import mujoco as mj
import numpy as np
from backend import TransportSearchFailure, fk
from rua_g2.body import Bound
from rua_r05m.simple_framework import SimpleRelocate

root=Path(__file__).parent
src=json.loads((root/'input.json').read_text())
with contextlib.redirect_stdout(io.StringIO()):
    ctx=runpy.run_path(str(root.parent/'I01-H11/check.py'))
s=ctx['sim']
p=SimpleRelocate(semantic_port=19999)
assert type(s) is p.sim_class
s.cfg=p.setup()[0]
s.cfg['window04']=False
s.stages=[];s.plans={};s.view_plans={};s.previews={}
s.d.qpos[:18]=src['before']['joint_state']['position']
mj.mj_forward(s.m,s.d)
assert np.allclose(fk(s.d),src['before']['tcp_pose']['T_base_tcp'],atol=1e-12,rtol=0)
def state():return [x.tobytes() for x in (s.d.qpos,s.d.qvel,s.d.ctrl)]+[s.d.time]
before=state()
out=dict(preview=[],placement=[],physics_steps=0,generations=0)
def forbid(*a,**k):raise AssertionError('unexpected external effect')
with patch.object(mj,'mj_step',forbid),patch.object(s,'move',forbid),patch('socket.socket.connect',forbid),patch('plan.Planner.check',forbid):
    s.snap=s.stamp='f'
    s.scene_state=(s.d.time,s.d.qpos.tobytes(),0)
    parent=next(c for c in Bound.__mro__[1:] if 'preview' in vars(c))
    for initial in ['missing',None,.062]:
        if initial!='missing':s.grasp_height=initial
        for error in [False,True]:
            def preview(self,*a):
                self.grasp_height=.019
                if error:raise ValueError('synthetic abort')
                return dict(options=[])
            with patch.object(parent,'preview',preview):
                try:Bound.preview(s,'f','D415',0)
                except ValueError as e:assert error and str(e)=='synthetic abort'
                else:assert not error
            assert vars(s).get('grasp_height','missing')==initial and state()==before
            out['preview'].append([initial,error,getattr(s,'grasp_height',.05)])
    s.grasp_height=src['height']
    for i,case in enumerate(['empty','native_ik','plain','mixed','empty']):
        s.snap=str(i)
        args=dict(src['intent'],snapshot_id=s.snap,after_operation=i)
        with contextlib.ExitStack() as stack:
            record=stack.enter_context(patch('backend.put'))
            if case=='native_ik':
                # Synthetic contact prerequisites only. No payload dynamics.
                from backend import PADS
                stack.enter_context(patch.object(s,'touch',return_value=PADS))
                stack.enter_context(patch.object(s.planner,'payload',True))
            if case in ('plain','mixed'):
                err=ValueError('bounded_transport_search_failed') if case=='plain' else TransportSearchFailure(
                    [dict(result=r) for r in ['support_ik','carry_blocked','support_ik']])
                stack.enter_context(patch.object(s,'place',side_effect=err))
            r=p.call(s,'place_on_support',args,dict(observations=[],search=[]))
            assert r['status']=='stopped' and not r['partial'] and r['refresh_required'],r
            assert r['attempt_id']==s.ops[i]['attempt_id'] and state()==before
            counts=r.get('transport_search',{}).get('first_failed_check_counts')
            if case=='native_ik':
                assert record.call_args.args[1]==src['expected']
                assert counts==dict(transport_ik=9)
            elif case=='mixed':assert counts==dict(support_ik=2,carry_blocked=1)
            else:assert 'transport_search' not in r
            out['placement'].append([case,r['reason'],counts])
    assert len({o['attempt_id'] for o in s.ops})==5
print(json.dumps(out,indent=2))
