"""Control the writer clock without a model, a robot or a physics claim."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
from threading import get_ident,Event,Thread
from queue import Queue
from .idle_clock import IdleClock
from .carry_change import STOP
from .stream import next_piece


class TestIdle(TestCase):
    def setUp(self):
        self.log=[]
        self.time=0
        self.owner=get_ident()
        self.s=NS(d=NS(time=4.),locked=False,snap=None)
        self.c=NS(sim=self.s,actor=NS(writes={'execute_grasp_attempt','place_on_support'}),
            owner=NS(isolated=False,busy=False),active=None,terminal=None,stream=NS(unknown=False),
            emit=lambda name,**v:self.log.append((name,v)))
        self.cl=self.c.stream.idle_clock=IdleClock(self.c,now=lambda:self.time)
        self.grasp=dict(id='a',value=dict(attempt_id='a1',status='completed',stages=['lift']))
        self.stop=dict(id='b',value=dict(attempt_id='b1',status='stopped',reason=STOP,stages=['carry']))
        p=patch('rua_r08f.idle_clock.step_idle',self.step)
        p.start()
        self.addCleanup(p.stop)

    def step(self,c,n):
        self.assertEqual(get_ident(),self.owner)
        c.sim.d.time+=n*.001

    def test_elapsed_not_poll_count(self):
        self.cl.after(1,'execute_grasp_attempt',self.grasp)
        for self.time in (10,1_000_000,24_200_001,24_200_001,31_358_004,130_480_012):
            self.cl.tick()
        self.time+=4_500_000
        self.cl.tick(final=True)
        self.assertEqual(self.log[-1][1]['ticks'],134)
        self.assertAlmostEqual(self.s.d.time,4.134)
        v=dict(clock=dict(sample_s=self.s.d.time,note='frozen'))
        q=self.cl.observed(v)
        self.assertEqual(q['clock']['idle_integrated_ms'],134)
        self.assertEqual(q['clock']['sample_s'],self.s.d.time)
        self.assertNotIn('idle_integrated_ms',v['clock'])
        self.assertNotEqual(q['clock']['note'],v['clock']['note'])
        self.assertFalse(self.cl.active)

    def test_new_snapshot_ends_window_and_release_disarms(self):
        self.cl.after(1,'place_on_support',self.stop)
        self.cl.tick(final=True)
        self.s.snap='new'
        self.cl.after(2,'get_robot_snapshot',dict(id='m',value={'snapshot_id':'new'}))
        self.assertFalse(self.cl.active)
        self.s.snap=None
        self.cl.after(2,'place_on_support',dict(id='f',value=dict(attempt_id='f1',
                            status='stopped',stages=[])))
        self.assertTrue(self.cl.active)
        self.cl.tick(final=True)
        self.cl.after(3,'place_on_support',dict(id='r',value=dict(attempt_id='r1',
                            status='completed',stages=['carry','lower','release','withdraw'])))
        self.assertFalse(self.cl.active or self.cl.possible)

    def test_guard_stays_terminal_while_stream_drains(self):
        self.cl.after(1,'place_on_support',self.stop)
        self.time=42_200_000
        def guard(c,n):
            c.sim.d.time+=.003
            c.sim.locked=True
            raise ValueError('load_guard_stop')
        q=Queue()
        q.put('final')
        with patch('rua_r08f.idle_clock.step_idle',guard):
            self.assertEqual(next_piece(self.c.stream,q),'final')
        self.assertEqual(self.log[-1][1]['guard'],'load_guard_stop')
        self.assertEqual(self.log[-1][1]['ticks'],3)
        self.assertEqual(self.cl.elapsed_ms,3)
        self.assertTrue(self.c.stream.unknown and self.s.locked)
        self.assertEqual(self.c.terminal,'safety_stop')
        self.assertFalse(self.cl.active)

    def test_unknown_and_busy_are_not_integrated(self):
        self.c.owner.isolated=True
        self.cl.after(1,'place_on_support',self.stop)
        self.assertFalse(self.cl.active)
        self.c.owner.isolated=False
        self.cl.after(1,'place_on_support',self.stop)
        self.c.owner.busy=True
        with self.assertRaisesRegex(RuntimeError,'ownership'):
            self.cl.tick()
        self.assertEqual(self.s.d.time,4.)

    def test_stream_wait_only_on_owner(self):
        self.cl.after(1,'place_on_support',self.stop)
        q=Queue()
        done=Event()
        failures=[]
        def producer():
            try:self.cl.tick()
            except RuntimeError as exc:failures.append(str(exc))
            self.time=25_000_000
            done.wait(1.)
            q.put('readable')
        def progress(c,n):
            self.step(c,n)
            done.set()
        th=Thread(target=producer)
        th.start()
        with patch('rua_r08f.idle_clock.step_idle',progress):
            self.assertEqual(next_piece(self.c.stream,q),'readable')
        th.join()
        self.assertEqual(failures,['invalid idle ownership'])
        self.assertTrue(done.is_set())
        self.assertAlmostEqual(self.s.d.time,4.025)
