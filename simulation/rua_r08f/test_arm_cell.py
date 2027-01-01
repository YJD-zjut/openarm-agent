"""No physical stepping or model invocation. Exercise the real isolated interpreter."""
import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from .stream import receive
from .test_stream import events
from .desktop import local_actor
from .arm_cell import ArmCell


class TestArmCell(TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sim=s=SimpleNamespace(run=Path(folder.name),ops=[],d=SimpleNamespace(time=.5),
                                  snap='s',locked=False)
        self.actor=a=local_actor('visual','journal','seeded',workspace='offer')
        _,tools,self.prompt,_=a.setup()
        self.assertIn('workspace',a.writes)
        a.streamed=False  # no physical body or fk in this test
        c=self.c=ArmCell(s,a,SimpleNamespace(n=0),dict(requests=[]))
        self.addCleanup(c.close)
        self.wire=c.prepare(0,dict(messages=[],tools=a.tools_for(s,tools)),[])
        self.calls=[]
        def dispatch(sim,n,kw,ev):
            self.calls.append(n)
            if n=='get_robot_snapshot':
                for k in ['d415','d435']:
                    (s.run/('s'+k+'.png')).write_bytes(k.encode())
                return dict(snapshot_id=s.snap)
            if n=='execute_grasp_attempt':
                s.ops.append(dict(status='completed',attempt_id='m'))
                return dict(status='completed',attempt_id='m',operation_number=1)
            return dict(contacts=['must be hidden'],measurement=20)
        a.call=dispatch

    def run_code(self,code,*,cid='A',key=None):
        args=dict(code=code)
        if key:args['key']=key
        raw=json.dumps(args)
        packets=list(events(raw,step=3,cid=cid))
        def parts():
            yield from packets[:-2]
            self.assertFalse(self.c.owner.busy)
            self.assertEqual(self.calls,self.before)
            yield from packets[-2:]
        self.before=list(self.calls)
        msg=json.loads(receive(self.c.stream,0,parts(),BytesIO()))['choices'][0]['message']
        self.c.accept(0,msg)
        return self.c.invoke(0,cid,'workspace',args)

    def test_original_permissions_and_stream_scope(self):
        base=local_actor('visual','journal','seeded')
        cfg,tools,task,_=base.setup()
        cfg2,offered,prompt,_=local_actor('visual','journal','seeded',workspace='offer').setup()
        self.assertEqual((cfg,tools,task),(cfg2,offered[:-1],prompt))
        self.assertTrue(self.wire['stream'])
        self.assertNotIn('stream',self.c.primary)
        self.assertEqual(self.actor.writes-{'workspace'},base.writes)

    def test_notebook_offers_same_actions_and_task(self):
        a=local_actor('visual','journal','seeded',workspace='request')
        b=local_actor('visual','journal','seeded',workspace='notebook')
        cfg,tools,prompt,_=a.setup()
        cfg2,spec,task,_=b.setup()
        self.assertEqual((cfg,tools,task),(cfg2,spec[1:]+spec[:1],prompt))
        self.assertTrue(b.system.endswith(a.system))
        self.assertEqual(a.writes,b.writes)

    def test_read_and_native_same_owner(self):
        ret=self.run_code("v=call('get_robot_state')\nresult=v['measurement']+2",key='x')
        self.assertEqual(ret['output'],{'result':22})
        self.assertNotIn('contacts',str(ret))
        k=ret['components'][0]['id']
        self.assertEqual(self.c.owner.calls,{k:'returned'})
        self.assertIn(k,self.c.receipts)
        with self.assertRaises(RuntimeError):self.c.invoke(0,'A','workspace',{})
        with self.assertRaises(RuntimeError):self.c.invoke(1,k,'get_robot_state',{})
        self.assertEqual(self.c.invoke(1,'B','get_robot_state',{}),dict(measurement=20))
        self.assertEqual(self.run_code("saved['x']+8",cid='C')['output']['result'],30)
        self.assertEqual(self.calls,['get_robot_state']*2)

    def test_image_identity(self):
        r=self.run_code("result=call('get_robot_snapshot')['snapshot_id']")
        self.assertEqual(r['output'],dict(result='s'))
        self.assertEqual(r['components'][0]['images'],2)
        self.assertEqual([q['text'] for q in r['_feedback_images'][::2]],['d415','d435'])
        self.assertNotIn('_feedback_images',self.c.receipts['A'])

    def test_late_bad_code_no_dispatch(self):
        for j,code in enumerate(["call('get_robot_state')\nimport os", "call('workspace',code='2')",
                     "call('execute_grasp_attempt',preview_id=3)", "call('not_a_tool')"]):
            r=self.run_code(code,cid=str(j))
            self.assertEqual(r['status'],'not_started',r)
        self.assertFalse(self.c.owner.calls)
        self.assertFalse(self.calls)

    def test_live_state_check_each_rpc(self):
        self.c.mode='off'
        def accepted(sim,tool,kw,ev):
            self.calls.append(tool)
            sim.ops.append(dict(status='completed',attempt_id='m'))
            self.c.active['attempt']='m'
            return dict(status='completed',operation_number=1,attempt_id='m',error=dict(delta=0.01))
        self.actor.call=accepted
        with patch('rua_r08m.foundation.native.feedback',return_value={'end_s':1}):
            r=self.run_code("a=call('execute_grasp_attempt',preview_id='one')\n"
                            "call('execute_grasp_attempt',preview_id='two')\ncall('get_robot_state')")
        self.assertEqual(self.calls,['execute_grasp_attempt'])
        self.assertEqual(r['output']['stop']['value']['error'],'invalid_arguments')
        self.assertEqual(r['status'],'interrupted')
        self.assertEqual(r['components'][0]['result']['attempt_id'],'m')
        self.assertFalse(self.c.owner.isolated)

    def test_stops_propagate(self):
        for j,receipt in enumerate([dict(status='rejected',dispatched=False),
                                    dict(status='completed',partial=True),
                                    dict(halted=True,status='stopped'),
                                    dict(execution_unknown=True)]):
            self.actor.call=lambda *a:receipt
            r=self.run_code("call('execute_grasp_attempt',preview_id='p')\ncall('get_robot_state')",cid=str(j))
            self.assertEqual(len(r['components']),1)
            self.assertEqual(r['halted'],j==2)
            self.assertEqual(r['execution_unknown'],j==3)
        self.assertTrue(self.c.owner.isolated)
        self.assertFalse(self.calls)

    def test_no_replay_or_unlock_on_fault(self):
        def lost(*a):raise RuntimeError('transport failed')
        self.actor.call=lost
        with self.assertRaisesRegex(RuntimeError,'transport failed'):
            self.run_code("call('execute_grasp_attempt',preview_id='p')")
        self.assertTrue(self.c.owner.isolated)
        self.assertEqual(list(self.c.owner.calls.values()),['unknown'])
        self.assertIsNone(self.c.stream.pending_cell)

    def test_multi_call_no_streamed_prefix_and_duplicate_rejection(self):
        def obj(i,args):
            return dict(id=i,function=dict(name='workspace',arguments=args))
        v=dict(code="call('get_robot_state')")
        self.c.accept(0,dict(tool_calls=[obj('A',json.dumps(v)),obj('B','{"code":"one","code":"two"}')]))
        self.assertEqual(self.c.invoke(0,'A','workspace',v)['status'],'program_returned')
        self.assertEqual(self.c.invoke(0,'B','workspace',dict(code='two'))['status'],'not_started')
        self.assertEqual(self.calls,['get_robot_state'])
