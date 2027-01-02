"""Isolated unit controls. No live actor or robot."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
from .carry_change import AtCarryBoundary,CarryCell,TEXT,STOP
from .desktop import local_actor
from .upstream.steering import DuplexController,TurnPreempted
from .follow import FollowingCell


class Segment:
    failure=None
    def move(self,q,f,label):
        self.segments.append(label)
        if self.failure:
            raise ValueError(self.failure)
        return 'settled'


class Body(AtCarryBoundary,Segment):
    pass


class Carry(TestCase):
    def setUp(self):
        p=patch('rua_r08f.carry_change.pose',lambda d:dict(sim_s=d.time))
        p.start()
        self.addCleanup(p.stop)
        b=self.body=Body()
        b.d=NS(time=1.249,ctrl=[0.]*15+[.012])
        b.ops=[dict(attempt_id='x',operation_number=4)]
        b.stages=[dict(label='carry',initial_time=1.)]
        b.interrupt_turn=None
        b.segments=[]
        b.carry_controller=DuplexController()
        b.steering=b.carry_controller.steering
        f=self.cell=CarryCell.__new__(CarryCell)
        f.sim=b
        f.controller=b.carry_controller
        f.channel=b.steering
        f.actor=NS(carry_input='redirect_carry')
        f.issued_notice=False
        f.notices=[]
        f.timeline=NS(period=.25)
        self.record=[]
        f.emit=b.control_event=lambda name,**data:self.record.append((name,data))
        self.current=dict(cid='a',turn=5,attempt='x',operation=4,tool='place_on_support')
        f.controller.add_step_hook(f.input_on_step)

    def cue(self):
        b=self.body
        b.carry_controller.notify_native_step(1249,self.current)
        self.assertFalse(b.steering.has_pending())
        b.d.time=1.25
        b.carry_controller.notify_native_step(1250,self.current)
        b.carry_controller.notify_native_step(1251,self.current)
        self.assertEqual([k for k,_ in self.record],['carry_input'])

    def test_cancel_at_checked_carry_boundary(self):
        self.cue()
        b=self.body
        with self.assertRaisesRegex(ValueError,STOP):
            b.move(None,.012,'carry')
        self.assertEqual(b.segments,['carry'])
        self.assertEqual(b.d.ctrl[15],.012)
        self.assertTrue(b.steering.has_pending())
        self.assertEqual(b.interrupt_turn,5)
        self.assertEqual(self.cell.rpc(5,'a',[],[],'anything',{})['status'],'not_started')
        msg,=b.steering.drain()
        self.assertEqual(msg.message,TEXT['redirect_carry'])
        b.carry_controller.notify_native_step(1252,dict(self.current,turn=8,attempt='y'))
        self.assertEqual(self.record[-1][0],'carry_resumed')
        self.assertEqual(self.record[-1][1]['timing']['kind'],'user_steer')
        self.assertIsNone(b.interrupt_turn)

    def test_notice_does_not_cancel(self):
        self.cell.actor.carry_input='notice_carry'
        self.cue()
        self.assertEqual(self.cell.notices,[TEXT['notice_carry']])
        self.assertFalse(self.cell.channel.has_pending())
        self.assertEqual(self.body.move(None,.012,'carry'),'settled')
        self.assertIsNone(self.body.interrupt_turn)

    def test_guard_failure_dominates(self):
        self.cue()
        self.body.failure='load_guard_stop'
        with self.assertRaisesRegex(ValueError,'load_guard_stop'):
            self.body.move(None,.012,'carry')
        self.assertIsNone(self.body.interrupt_turn)

    def test_different_attempt_or_safety_event_is_not_translated(self):
        b=self.body
        for trigger,attempt in ((b.steering.push_steering,'earlier'),
                                (b.steering.push_safety_stop,'x')):
            ev=trigger('stop',attempt=attempt)
            with self.assertRaises(TurnPreempted) as failure:
                b.move(None,.012,'carry')
            self.assertIs(failure.exception.event,ev)
            b.steering.drain()

    def test_original_and_carry_views(self):
        for kind in TEXT:
            for history in ('event_window','receipts'):
                a=local_actor('samples',history,'observed',kind,workspace='coder')
                a.setup()
                self.assertIs(a.runtime_class,CarryCell)
                self.assertTrue(a.observed_sweep)
                self.assertEqual(a.clearance_view,history=='event_window')
        old=local_actor('samples','event_window','observed','framed_pair',workspace='coder')
        self.assertIs(old.runtime_class,FollowingCell)
        self.assertFalse(issubclass(old.sim_class,AtCarryBoundary))
