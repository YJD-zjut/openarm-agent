import unittest
from rua_r06.monitoring import accept


class Monitoring(unittest.TestCase):
    def setUp(self):
        self.cmd=dict(xyz=[0,0,.1],quat=[1,0,0,0],watch_pixel=dict(pixel=[10,20],rgb=[0,0,255]))
        self.state=dict(legacy_transfer=False,sensor=True,continuous=True,closed=True,
                        facts=dict(empty=False,supported=False,opposed_recent=True))

    def test_sensor_has_no_count_or_first_transfer_gate(self):
        self.assertTrue(accept(self.cmd,**self.state))
        self.assertTrue(accept(self.cmd,**self.state))
        self.assertFalse(accept(dict(xyz=[0,0,.1],quat=[1,0,0,0]),**self.state))

    def test_legacy_scope_kept(self):
        self.state.update(sensor=False,legacy_transfer=True)
        self.assertTrue(accept(self.cmd,**self.state))

    def test_unknown_supported_or_empty_not_airborne_permission(self):
        for key,value in [('continuous',False),('closed',False),('sensor',False),
                          ('facts',dict(empty=False,supported=True,opposed_recent=True)),
                          ('facts',dict(empty=True,supported=False,opposed_recent=False)),
                          ('facts',None)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                accept(self.cmd,**dict(self.state,**{key:value}))

    def test_not_a_gripper_or_malformed_pixel(self):
        with self.assertRaises(ValueError):accept(dict(self.cmd,grip=-1),**self.state)
        self.cmd['watch_pixel']['pixel']=[384,0]
        with self.assertRaises(ValueError):accept(self.cmd,**self.state)


class BodyStub:
    diagnostic=unknown=readonly=False
    def __init__(self):
        from types import SimpleNamespace
        import numpy as np
        self.seen=set();self.log=SimpleNamespace(inflight=False);self.events=[];self.writes=0
        self.snapshot=dict(snapshot_id='s',state_id='b')
        self.arm=SimpleNamespace(data=dict(agentview=np.zeros((384,384,3),dtype=np.uint8)))
        self.state='b'
    def current(self):return dict(id=self.state)
    def event(self,k,**kw):self.events.append((k,kw))
    def feedback(self,c,r):return r
    def actor(self,c,n,a):
        self.writes+=1
        self.prepare_motion(n,a,self.current())
        return dict(status='motion_completed')
    def prepare_motion(self,n,a,s):return {},dict(xyz=[0,0,.2],quat=[1,0,0,0]),54


from rua_r06.monitoring import MonitoredMotion
class Session(MonitoredMotion,BodyStub):pass


class Invocation(unittest.TestCase):
    def test_explicit_selection_does_not_move(self):
        s=Session()
        r=s.actor('q','monitor_next_move',dict(snapshot_id='s',pixel=[2,3]))
        self.assertEqual(r['status'],'read');self.assertEqual(s.writes,0)
        r=s.actor('m','move',{})
        self.assertEqual(s.writes,1);self.assertIsNone(s.active_monitor)
        self.assertIsNone(s.pending_monitor)

    def test_stale_monitor_never_degrades_to_unmonitored_move(self):
        s=Session();s.actor('q','monitor_next_move',dict(snapshot_id='s',pixel=[2,3]))
        s.state='new'
        self.assertEqual(s.actor('m','move',{})['status'],'not_started')
        self.assertEqual(s.writes,0)
        self.assertEqual(s.actor('m2','move',{})['status'],'motion_completed')

    def test_unknown_and_duplicate(self):
        s=Session();s.unknown=True
        self.assertEqual(s.actor('q','monitor_next_move',dict(snapshot_id='s',pixel=[2,3]))['status'],'not_started')
        with self.assertRaises(ValueError):s.actor('q','monitor_next_move',{})
        self.assertEqual(s.writes,0)

    def test_monitor_attaches_only_actual_move_not_preview(self):
        s=Session();s.actor('q','monitor_next_move',dict(snapshot_id='s',pixel=[2,3]))
        self.assertNotIn('watch_pixel',s.prepare_motion('move',{},s.current())[1])
        s.active_monitor=s.pending_monitor
        self.assertIn('watch_pixel',s.prepare_motion('move',{},s.current())[1])
        self.assertNotIn('watch_pixel',s.prepare_motion('preview_move',{},s.current())[1])


class NativeContract(unittest.TestCase):
    def test_actual_parser_keeps_native_parameters_and_rejects_action_mix(self):
        from rua_r06.read_pair import PlanReads
        from rua_r05.duplex import DuplexSession
        from rua_r05.test_pure_read_batches import choice
        from types import SimpleNamespace
        class Native(MonitoredMotion,PlanReads,DuplexSession):pass
        s=object.__new__(Native)
        s.diagnostic=s.unknown=s.readonly=False
        s.log=SimpleNamespace(inflight=False)
        args=dict(snapshot_id='real',pixel=[2,3])
        got=s.parse_calls(choice(('monitor_next_move',args)),{'snapshot_id':'real'},spatial=True)
        self.assertEqual(got,[('0','monitor_next_move',args)])
        got=s.parse_calls(choice(('monitor_next_move',args),('move',{})),{'snapshot_id':'real'},spatial=True)
        self.assertTrue(all(name=='invalid_batch' for _,name,_ in got))

    def test_actual_launcher_requires_explicit_flag(self):
        from rua_r06.__main__ import main
        from unittest.mock import patch
        with patch('rua_r05.run.run') as run:
            main(['panda','--','--id','R06S009','--scene','R05W','--motion-monitor',
                  '--plan-images','--duplex','--task-file','rua_r05/protocol/R05S003.txt'])
            self.assertTrue(issubclass(run.call_args.kwargs['plan_read_mixin'],MonitoredMotion))
            self.assertTrue(run.call_args.args[0].motion_monitor)
        with patch('rua_r05.run.run') as run:
            main(['panda','--','--id','R06S009','--scene','R05W',
                  '--task-file','rua_r05/protocol/R05S003.txt'])
            self.assertFalse(run.call_args.args[0].motion_monitor)


class FeedbackRegressions(unittest.TestCase):
    def test_invalid_pixel_is_structured_refusal_before_indexing(self):
        for pixel in ([384,0],[-1,0],[0,384],[0.5,2],[True,2],[]):
            s=Session()
            result=s.actor('q','monitor_next_move',dict(snapshot_id='s',pixel=pixel))
            self.assertEqual(result['status'],'not_started')
            self.assertEqual(s.writes,0)
            self.assertFalse(hasattr(s,'pending_monitor'))

    def test_worker_configuration_not_shadowed_by_observation(self):
        import ast
        from pathlib import Path
        tree=ast.parse(Path('panda11.py').read_text())
        worker=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='worker')
        # Worker argument signal identifies the experiment profile; no later
        # store is permitted to change its truthiness after a monitored move.
        stores=[n for n in ast.walk(worker) if isinstance(n,ast.Name) and n.id=='signal' and isinstance(n.ctx,ast.Store)]
        self.assertEqual(stores,[])
