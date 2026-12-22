import tempfile,unittest,base64,hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from rua_r05.plan_image_view import PlanImageMixin


class OptionalImage(unittest.TestCase):
    def session(self):
        class Parent:
            diagnostic=None;model_tools=[]
            def actor(self,*a):return ('parent',a)
            def current(self):return dict(id='state')
            def check_binding(self,r,s,same):return same and self.fresh
            def event(self,*a,**kw):self.events.append((a,kw))
            def feedback(self,cid,r):return r
        class Session(PlanImageMixin,Parent):pass
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        s=Session();s.arm=SimpleNamespace(run=Path(d.name),data={})
        s.log=SimpleNamespace(inflight=None,obs='obs',decide=lambda *a:None)
        s.seen=set();s.events=[];s.source='self';s.unknown=False;s.readonly=False;s.fresh=True
        s.snapshot=dict(state_id='state',snapshot_id='snap');s.plans={'p':dict(ref='p',state='state',snapshot='snap')};s.paths={'p':[[0]*7]};s.extra=None
        return s
    def test_bound_image_delivered_without_execution_or_new_capture(self):
        s=self.session()
        with patch('rua_r05.plan_image_view.draw',return_value=(np.zeros((384,384,3),dtype=np.uint8),{'scope':'test derivative'}))as render:
            r=s.actor('call','plan_image',dict(ref='p',camera='agentview'))
        self.assertEqual(r['status'],'read');self.assertFalse(r['new_capture']or r['executed'])
        self.assertIsNone(r['execution_authorization'])
        raw=base64.b64decode(s.extra['content'][1]['image_url']['url'].partition(',')[2])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),r['image_sha256'])
        self.assertEqual((s.arm.run/r['image_path']).read_bytes(),raw)
        self.assertEqual(render.call_args.kwargs['source_snapshot'],s.snapshot)
        with self.assertRaises(ValueError):s.actor('call','plan_image',dict(ref='p',camera='agentview'))
    def test_stale_unknown_readonly_and_unexpected_arguments_do_not_render(self):
        for cause in ('fresh','unknown','readonly','inflight','snapshot','invalid'):
            s=self.session();args=dict(ref='p',camera='agentview')
            if cause=='fresh':s.fresh=False
            elif cause in ('unknown','readonly'):setattr(s,cause,True)
            elif cause=='inflight':s.log.inflight=('existing',)
            elif cause=='snapshot':s.snapshot=None
            else:args['execute']=True
            with patch('rua_r05.plan_image_view.draw')as render:
                r=s.actor('a','plan_image',args);render.assert_not_called()
            self.assertEqual(r['status'],'not_started');self.assertFalse(r['dispatched'])
            self.assertIsNone(s.extra)
    def test_existing_tools_and_original_isolation_delegated(self):
        s=self.session();self.assertEqual(s.actor('a','move',{})[0],'parent')
        s.diagnostic={'unknown':'preserved'}
        self.assertEqual(s.actor('b','plan_image',{})[0],'parent')
        self.assertFalse(s.model_tools)

    def test_actual_integrated_parser_and_optional_cli(self):
        import json
        from rua_r05.workspace import Session as Existing
        from rua_r05.run import arguments
        class Candidate(PlanImageMixin,Existing):pass
        s=object.__new__(Candidate)
        choice=dict(finish_reason='tool_calls',message=dict(tool_calls=[dict(type='function',id='model-call',function=dict(name='plan_image',arguments=json.dumps(dict(ref='p',camera='agentview'))))]))
        parsed=s.parse_calls(choice,dict(snapshot_id='s'),spatial=True)
        self.assertEqual(parsed,[('model-call','plan_image',dict(ref='p',camera='agentview'))])
        with tempfile.TemporaryDirectory()as d:
            path=Path(d)/'goal';path.write_text('Pick up the cube.')
            base=['--id','R05S999','--scene','R04F','--task-file',str(path)]
            default=arguments(base);enabled=arguments(base+['--plan-images'])
        self.assertFalse(default.plan_images);self.assertTrue(enabled.plan_images)
        self.assertEqual(default.task,enabled.task)
