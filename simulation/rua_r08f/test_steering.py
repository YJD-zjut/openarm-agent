"""F206. No HTTP or simulation integration. Real controller library and sandbox."""
import json
from io import BytesIO
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from rua_r08m.foundation.retime import profile,load
from .desktop import local_actor
from .steering import SteeredCell, stop_commands, stop_reference, TEXT
from .stream import receive
from .test_stream import events


class Braking(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        with patch.dict(os.environ,R04_OUTPUT=tmp.name):
            load.cache_clear()
            load()
        cls.addClassCleanup(load.cache_clear)

    def test_earlier_in_bounds_and_end(self):
        for base,tick in [(650,50),(1000,200),(2981,650),(3100,650)]:
            track,meta=profile(base)
            p,info=stop_reference(base,tick)
            self.assertEqual(p[0],track[tick,0])
            self.assertTrue((np.diff(p)>0).all())
            self.assertLess(p[-1],1.)
            self.assertLess(tick+info['brake_ms'],meta['reference_ms'])
            self.assertTrue((np.array(info['path_peak_vaj'])<=np.array(meta['path_bounds_vaj'])*(1+1e-9)).all())
        for tick in [0,2150,4290,4299]:
            with self.assertRaises(ValueError):
                stop_reference(3100,tick)

    def test_rescaled_brake_obeys_velocity_and_endpoint(self):
        for base,tick in ((650,50),(1000,200),(2981,650),(3100,2150)):
            x,meta=profile(base)
            p,info=stop_reference(base,tick,short=True)
            bounds=info['path_bounds_vaj']
            self.assertEqual(p[0],x[tick,0])
            self.assertLess(p[-1],1.)
            self.assertTrue((np.diff(p)>0).all())
            self.assertEqual(bounds[0],meta['path_bounds_vaj'][0])
            np.testing.assert_allclose(bounds,[1.5e3/base,6e6/(base*650),12e9/(base*650**2)])
            self.assertTrue((np.array(info['path_peak_vaj'])<=np.array(bounds)*(1+1e-9)).all())
            if base==2981:
                self.assertLess(info['brake_ms'],stop_reference(base,tick)[1]['brake_ms'])
        with self.assertRaises(ValueError):
            stop_reference(2981,4133,short=True)

    def test_empty_only_fresh_and_second_sweep(self):
        a=np.r_[np.zeros(7),.044]
        b=np.r_[np.linspace(.1,.3,7),.044]
        path,meta=profile(2981)
        knot=a+(b-a)*path[650,0]
        q=[]
        s=NS(m=NS(opt=NS(timestep=.001),actuator_ctrlrange=np.array([[-1.,1.]]*15+[[.012,.044]])),
             d=NS(ctrl=np.r_[np.zeros(8),knot],qpos=np.zeros(17)),locked=False,
             planner=NS(allowed=None,payload=None,check=lambda d,x:q.append(x)))
        st=dict(retiming=meta,label='approach')
        cmd,info=stop_commands(s,st,a,b,650)
        self.assertEqual(info['sweep_nodes'],len(cmd)+2)
        np.testing.assert_array_equal(q[0][2:],cmd[:,:7])
        np.testing.assert_array_equal(q[0][1],knot[:7])
        np.testing.assert_array_equal(cmd[:,7],.044)
        s.planner.check=lambda *args:['collision']
        with self.assertRaisesRegex(ValueError,'sweep'):
            stop_commands(s,st,a,b,650)
        for flag in ['payload','allowed']:
            setattr(s.planner,flag,'object')
            with self.assertRaisesRegex(ValueError,'ineligible'):
                stop_commands(s,st,a,b,650)
            setattr(s.planner,flag,None)
        s.d.ctrl[8]+=.0001
        with self.assertRaisesRegex(ValueError,'command'):
            stop_commands(s,st,a,b,650)


class Operator(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sim=s=NS(run=Path(tmp.name),ops=[],stages=[],d=NS(time=.45),snap=None,locked=False)
        a=self.actor=local_actor('samples','receipts','seeded','redirect',workspace='coder')
        _,self.tools,task,_=a.setup()
        self.hist=[dict(role='system',content=a.system),dict(role='user',content=task)]
        a.streamed=False
        c=self.c=a.runtime_class(s,a,NS(n=0,seen=set()),dict(requests=[]))
        self.addCleanup(c.close)
        self.data=dict(messages=self.hist,tools=a.tools_for(s,self.tools))
        self.wire=c.prepare(0,self.data,self.hist)
        self.assertIsInstance(c,SteeredCell)
        self.calls=[]

    def test_no_operator_leak(self):
        for fixture in ['notice','redirect','redirect_short','redirect_routed','ordinary']:
            actor=local_actor('samples','receipts','seeded',fixture,workspace='coder')
            cfg,tools,task,_=actor.setup()
            self.assertEqual(actor.system,self.actor.system)
            self.assertEqual(task,self.hist[1]['content'])
            self.assertEqual(tools,self.tools)
            self.assertEqual(actor.methods,self.actor.methods)
        for v in TEXT.values():
            self.assertNotIn(v,json.dumps(self.wire))

    def test_redirect_while_sse_active(self):
        c=self.c
        pending,arrived=Event(),Event()
        def writer(sim,name,args,ev):
            self.calls.append(name)
            pending.set()
            self.assertTrue(arrived.wait(3))
            return dict(status='completed')
        self.actor.call=writer
        code="a=call('get_robot_state')\nb=call('get_robot_state')\nresult=2"
        args=dict(code=code,key='r')
        raw=json.dumps(args)
        k=raw.index('\\n')+2
        def source():
            yield from list(events(raw[:k],cid='X'))[:-2]
            if not pending.wait(3):
                raise RuntimeError('reader did not overlap a real call')
            c.channel.push_steering(TEXT['redirect'])
            arrived.set()
            yield from list(events(raw[k:],cid='X'))[3:]
        msg=json.loads(receive(c.stream,0,source(),BytesIO()))['choices'][0]['message']
        c.accept(0,msg)
        r=c.invoke(0,'X','workspace',args)
        self.assertEqual(self.calls,['get_robot_state'])
        self.assertEqual(r['status'],'interrupted')
        self.assertEqual(len(r['components']),1)
        self.assertEqual(r['components'][0]['result']['status'],'completed')
        self.assertEqual(r['output']['stop']['reason'],'new_instruction')
        self.assertFalse(c.stream.saved)
        self.assertFalse(c.invoke(0,'other','workspace',args)['dispatched'])
        r.pop('_feedback_images')
        self.hist.extend([dict(msg,role='assistant'),dict(role='tool',content=json.dumps(r),tool_call_id='X')])
        wire=c.prepare(1,self.data,self.hist)
        self.assertFalse(c.channel.has_pending())
        self.assertEqual(wire['messages'][-1],dict(role='user',content=TEXT['redirect']))
        self.assertEqual(json.loads(wire['messages'][-2]['content']),r)
        self.assertEqual(sum(x.get('content')==TEXT['redirect'] for x in c.prepare(2,self.data,self.hist)['messages']),1)

    def test_typed_channel_independent_of_feedback(self):
        c=self.c
        c.mode='off'
        c.active=dict(operation=1,start_s=.45,turn=0,cid='a')
        s=self.sim
        s.stages=[dict(label='approach')]
        s.ops=[dict(operation_number=1,attempt_id='A')]
        with patch('rua_r08f.steering.pose',return_value={}):
            s.d.time=1.099
            c.progress()
            self.assertFalse(c.issued_notice)
            s.d.time=1.1
            c.progress()
            c.progress()
            self.assertEqual(len(c.channel.history),1)
            self.assertTrue(c.channel.has_pending())
        c.active=None

    def test_neutral_notice_does_not_preempt(self):
        self.actor.operator_input='notice'
        c=self.c
        c.mode='off'
        c.active=dict(operation=1,start_s=.45,turn=0,cid='a')
        self.sim.stages=[dict(label='approach')]
        self.sim.ops=[dict(operation_number=1,attempt_id='A')]
        with patch('rua_r08f.steering.pose',return_value={}):
            self.sim.d.time=1.1
            c.progress()
        c.active=None
        self.assertFalse(c.channel.has_pending())
        self.assertEqual(c.prepare(1,self.data,self.hist)['messages'][-1]['content'],TEXT['notice'])
