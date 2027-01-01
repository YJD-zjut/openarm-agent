"""F186. Protocol barriers only, no service, credentials, simulation or clocks to win."""
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, get_ident
from types import SimpleNamespace
from unittest import TestCase

from .arm_cell import ArmCell, checked_prefix
from .cell import Cell
from .desktop import local_actor
from .stream import receive
from .test_stream import events


class Early(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sim=s=SimpleNamespace(run=Path(tmp.name),ops=[],d=SimpleNamespace(time=.5),
                                   snap='s',locked=False)
        self.actor=a=local_actor('samples','journal','seeded',workspace='duplex')
        _,tools,_,_=a.setup()
        a.streamed=False
        self.c=c=ArmCell(s,a,SimpleNamespace(n=0,seen=set()),dict(requests=[]))
        self.addCleanup(c.close)
        self.wire=c.prepare(0,dict(messages=[],tools=a.tools_for(s,tools)),[])
        self.calls=[]
        self.enter=Event()
        self.tail=Event()
        self.owner=get_ident()
        self.result=dict(measurement=6)
        def dispatch(sim,name,args,ev):
            self.assertEqual(get_ident(),self.owner)
            self.calls.append(name)
            self.enter.set()
            self.assertTrue(self.tail.wait(3),'reader blocked by writer')
            if isinstance(self.result,Exception):
                raise self.result
            return dict(self.result)
        a.call=dispatch

    def marks(self,event):
        rows=[json.loads(x) for x in (self.sim.run/'runtime.jsonl').read_text().splitlines()]
        return [x for x in rows if x['event']==event]

    def go(self,code,*,malformed='',disconnect=False):
        args=dict(code=code,key='r')
        raw=json.dumps(args,ensure_ascii=False)
        cut=raw.index('\\n')+2
        first=list(events(raw[:cut],cid='A'))
        packets=list(events(raw[cut:]+malformed,cid='A'))
        def source():
            self.assertNotEqual(get_ident(),self.owner)
            yield from first[:-2]
            self.assertTrue(self.enter.wait(3),'no independent early commit')
            self.assertTrue(self.c.owner.busy)
            self.assertFalse(self.c.stream.saved)
            if not disconnect:
                yield from packets[3:-1]
            self.tail.set()
            if not disconnect:
                yield packets[-1]
        stream=receive(self.c.stream,0,source(),BytesIO())
        msg=json.loads(stream)['choices'][0]['message']
        self.c.accept(0,msg)
        return self.c.invoke(0,'A','workspace',args)

    def test_end_only_camera_does_not_occupy_model_slot(self):
        self.c.mode='end'
        self.result=dict(status='completed')
        r=self.go("q=call('execute_grasp_attempt',preview_id='p')\nresult=q")
        self.assertEqual(self.calls,['execute_grasp_attempt'])
        self.assertEqual(r['status'],'program_returned')
        self.assertEqual(len(self.marks('prefix_admitted')),1)

    def test_owner_and_reader_overlap_no_replay(self):
        r=self.go("q=call('get_robot_state')\nresult=q['measurement']+9")
        self.assertEqual(self.calls,['get_robot_state'])
        self.assertEqual(self.c.stream.saved,{'r':15})
        self.assertEqual(r['status'],'program_returned')
        self.assertEqual(r['components'],[v['component'] for v in self.marks('prefix_receipt')])
        self.assertLess(self.marks('runtime_call')[0]['host_ns'],self.marks('stream_end')[0]['completed_ns'])
        with self.assertRaises(RuntimeError):
            self.c.invoke(0,'A','workspace',{})

    def test_halt_stops_suffix(self):
        self.result=dict(status='stopped',halted=True)
        r=self.go("q=call('execute_grasp_attempt',preview_id='p')\ncall('get_robot_state')")
        self.assertEqual(self.calls,['execute_grasp_attempt'])
        self.assertEqual(r['status'],'stopped')
        self.assertNotIn('r',self.c.stream.saved)

    def test_bad_python_suffix_cannot_erase_effect(self):
        r=self.go("q=call('get_robot_state')\nimport os")
        self.assertEqual(self.calls,['get_robot_state'])
        self.assertEqual(r['status'],'interrupted')
        self.assertEqual(r['components'][0]['result'],self.result)
        self.assertNotIn('r',self.c.stream.saved)

    def test_disconnect_persists_receipt_and_quarantines(self):
        with self.assertRaisesRegex(ValueError,'unfinished'):
            self.go("q=call('get_robot_state')\nq",disconnect=True)
        self.assertEqual(len(self.marks('prefix_receipt')),1)
        self.assertFalse(self.c.stream.saved)
        self.assertIsNone(self.c.stream.pending_cell)
        self.assertFalse(self.c.decline(0,{},'actor'))
        with self.assertRaisesRegex(RuntimeError,'unreconciled'):
            self.c.prepare(1,{},[])

    def test_late_bad_envelope_no_resubmit(self):
        with self.assertRaises(ValueError):
            self.go("q=call('get_robot_state')\nq",malformed='{}')
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.marks('prefix_receipt')[0]['component']['result'],self.result)
        self.assertFalse(self.c.stream.saved)

    def test_unknown_write_and_fault(self):
        self.result=RuntimeError('lost')
        with self.assertRaisesRegex(RuntimeError,'lost'):
            self.go("q=call('execute_grasp_attempt',preview_id='p')\ncall('get_robot_state')")
        self.assertTrue(self.c.owner.isolated)
        self.assertEqual(list(self.c.owner.calls.values()),['unknown'])
        self.assertFalse(self.c.stream.saved)

    def test_live_staleness(self):
        self.sim.ops.append(dict(operation_number=1))
        self.tail.set()
        args=dict(code="call('execute_grasp_attempt',preview_id='p',after_operation=0)\ncall('get_robot_state')")
        msg=json.loads(receive(self.c.stream,0,events(json.dumps(args),cid='A'),BytesIO()))['choices'][0]['message']
        self.c.accept(0,msg)
        r=self.c.invoke(0,'A','workspace',args)
        self.assertFalse(self.calls)
        self.assertEqual(r['status'],'not_started')
        self.assertEqual(r['output']['stop']['value']['error'],'operation_identity')

    def test_partial_and_ambiguous(self):
        # Compare with strict wire. Even an upstream lenient decoder cannot
        # enable a write via an invalid JSON escape or a repeated key.
        for raw in [r'''{"code":"call('get_robot_state')''',
                    r'''{"code":"if True:\n    call('get_robot_state')\n''',
                    r'''{"code":"call('get_robot_\state')\n''',
                    r'''{"key":"a","key":"b","code":"call('get_robot_state')\n''',
                    r'''{"code":"call('get_robot_state')\n","extra":1}''']:
            c=Cell('a',{},float('inf'),lambda *a,**kw:None)
            try:
                for ch in raw:c.feed(ch)
                self.assertIsNone(checked_prefix(c),raw)
            finally:
                c.cancel()

    def test_compound_and_unicode(self):
        code="if True:\n    call('get_robot_state')\nelse:\n    q='🧪'\nresult=1\n"
        c=Cell('a',{},float('inf'),lambda *a,**kw:None)
        try:
            for ch in json.dumps(dict(key='值',code=code)):c.feed(ch)
            self.assertEqual(checked_prefix(c),dict(key='值',code=code))
            self.assertEqual(c.started,1)
            self.assertIn('else:',c.chunks[0])
        finally:
            c.cancel()

    def test_reused_response_or_call_never_authorizes_prefix(self):
        args=dict(code="call('get_robot_state')\n1")
        self.c.stream.used.add('completion')
        self.actor.ids.add('c')
        receive(self.c.stream,0,events(json.dumps(args)),BytesIO())
        self.assertFalse(self.c.owner.calls)
        self.assertFalse(self.marks('prefix_admitted'))

    def test_coder_surface_preserves_every_method_and_identity(self):
        from .arm_cell import notebook_context
        s=self.sim
        base=local_actor('samples','journal','seeded',workspace='duplex')
        cfg,api,task,budget=base.setup()
        hist=[dict(role='system',content='example')]
        for count in (0,1):
            s.ops=[dict(operation_number=i+1) for i in range(count)]
            menus=[]
            for mode in ('coder','coder-sealed'):
                a=local_actor('samples','journal','seeded',workspace=mode)
                other,t,goal,limit=a.setup()
                self.assertEqual((cfg,task,budget),(other,goal,limit))
                self.assertEqual(a.writes,self.actor.writes)
                self.assertEqual(t,[api[0]])
                methods=a.tools_for(s,a.methods)
                msg=notebook_context(hist,methods)
                docs=[json.loads(row) for row in msg[0]['content'].splitlines()[2:]]
                self.assertEqual(docs,[k['function'] for k in base.tools_for(s,api)[1:]])
                self.assertEqual(hist[0]['content'],'example')
                menus.append((a.system,msg))
            self.assertEqual(*menus)
