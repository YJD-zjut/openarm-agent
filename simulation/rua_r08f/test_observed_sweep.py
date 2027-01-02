from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from .observed_sweep import attach,solid,preview


class TestObserved(TestCase):
    def setUp(self):
        self.r=dict(status='completed',partial=False,halted=False,attempt_id='a',
                    operation_number=1,feedback_end={'evidence_id':'end'})
        self.op=dict(self.r,actual_before={'sim_time':0.},actual_after={'sim_time':1.},
            stages=['close','lift'],tool='execute_grasp_attempt',
            alignment={'estimate':{'d435':{'pixels':25}}})
        self.sim=NS(locked=False,snap=None,ops=[self.op],run='test',
                    stages=[dict(label='close',initial_time=0.)],
                    d=NS(time=1.,qpos=np.zeros(18),qvel=np.zeros(18),ctrl=np.zeros(16)))
        self.events=[]
        self.rt=NS(owner=NS(isolated=False,busy=False),terminal=None,sim=self.sim,
                   receipts={'c':deepcopy(self.r)},emit=lambda name,**kw:self.events.append(kw))

    def test_public_only(self):
        original=deepcopy(self.r)
        with patch('rua_r08f.observed_sweep.preview',return_value={'known':13}) as v:
            self.r['_feedback_images']=['original']
            replacement=attach(self.rt,'c',self.r)
            v.assert_called_once_with('test','c',original,self.sim.stages[0],{'pixels':25})
        self.assertEqual(self.rt.receipts['c'],dict(original,support_map={'known':13}))
        self.assertEqual(replacement,dict(self.r,support_map={'known':13}))
        self.assertNotIn('support_map',self.r)
        self.assertIsNone(self.events[0]['error'])

    def test_not_for_old_unsafe_or_missing(self):
        with patch('rua_r08f.observed_sweep.preview') as v:
            for change in (dict(status='stopped'),dict(partial=True),dict(feedback_end={}),
                    dict(execution_unknown=True),dict(halted=True),dict(attempt_id='other'),
                    dict(dispatched=False),dict(operation_number=0)):
                receipt=dict(self.r,**change)
                self.rt.receipts['c']=deepcopy(receipt)
                self.assertIs(attach(self.rt,'c',receipt),receipt)
            self.rt.receipts['c']=deepcopy(self.r)
            self.sim.d.time+=.001
            self.assertIs(attach(self.rt,'c',self.r),self.r)
            self.sim.d.time=1.
            self.rt.owner.isolated=True
            self.assertIs(attach(self.rt,'c',self.r),self.r)
            v.assert_not_called()

    def test_optional_failure_and_mutation(self):
        with patch('rua_r08f.observed_sweep.preview',side_effect=OSError()):
            self.assertIs(attach(self.rt,'c',self.r),self.r)
        self.assertEqual(self.rt.receipts['c'],self.r)
        self.assertEqual(self.events[0]['error'],'OSError')
        def change(*a):self.sim.d.ctrl[3]=1.
        with patch('rua_r08f.observed_sweep.preview',side_effect=change),self.assertRaises(RuntimeError):
            attach(self.rt,'c',self.r)

    def test_bad_observation_and_close(self):
        with self.assertRaises(ValueError):
            solid(dict(top=[.3,.1,.4],height=.05,span=[.05,.05],yaw=0,edge=True))
        with self.assertRaises(ValueError):
            preview(None,None,None,dict(label='close',actual_tcp=np.eye(4),finished_time=1.,
                                      plane_reference={'at_s':0.}),None)

    def test_no_new_motion_or_tools(self):
        from .desktop import local_actor
        def build(g):
            actor=local_actor('samples','event_window',g,'framed_pair',workspace='coder')
            self.assertEqual(actor.observed_sweep,g=='observed')
            return actor.setup(),actor.methods,actor.writes,actor.system,actor.sim_class.dispatch
        self.assertEqual(build('inspection'),build('observed'))
