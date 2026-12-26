import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from threading import Event
from rua_r06.watch import Watch


class Actor:
    def current(self):return dict(steps=11)
    def event(self,k,**kw):self.events.append((k,kw))
    def actor(self,cid,name,args):
        self.writes+=1
        self.unknown=self.failed
        return dict(execution='x',status='unconfirmed' if self.failed else 'motion_completed')


class Session(Watch,Actor):
    readonly=unknown=diagnostic=failed=False
    active_task='trial'
    active_task_event='a'
    review_mode='live'
    log=SimpleNamespace(inflight=False)
    writes=0


class Coverage(unittest.TestCase):
    def test_lifecycle(self):
        for failure in (True,False):
            with tempfile.TemporaryDirectory() as d:
                s=Session()
                s.events=[]
                s.arm=SimpleNamespace(run=Path(d))
                s.failed=failure
                def reader(root,folder,start,task,cid,mode,window):
                    self.assertTrue(window.wait(1))
                    return dict(status='advice',step=20,text='uncertain',evidence='hash',
                                capture_ns=window.started_ns,ready_ns=window.returned_ns+1)
                with patch('rua_r06.watch.advise',side_effect=reader):
                    s.actor('q','gripper',dict(command='close'))
                self.assertEqual(s.writes,1)
                self.assertEqual(hasattr(s,'extra'),not failure)
                self.assertEqual(s.events[-1][1]['projected'],not failure)

    def test_voluntary_review_priority(self):
        s=Session()
        s.pending_review=dict(question='review')
        with patch('rua_r06.watch.advise') as f:
            s.actor('q','gripper',dict(command='close'))
            f.assert_not_called()

    def test_late_advice_does_not_cross_goal_or_lock_or_existing_evidence(self):
        for mutation in ('goal','readonly','inflight','extra'):
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as d:
                s=Session()
                s.events=[]
                s.arm=SimpleNamespace(run=Path(d))
                s.log=SimpleNamespace(inflight=False)
                def actor(self,cid,name,args):
                    self.writes+=1
                    if mutation=='goal':self.active_task_event='new-goal'
                    elif mutation=='readonly':self.readonly=True
                    elif mutation=='inflight':self.log.inflight=True
                    elif mutation=='extra':self.extra={'role':'user','content':'existing physical evidence'}
                    return dict(execution='x',status='motion_completed')
                def advice(root,folder,start,task,cid,mode,window):
                    self.assertTrue(window.wait(1))
                    return dict(status='advice',step=20,text='old',evidence='hash',
                                capture_ns=window.started_ns,ready_ns=window.returned_ns+1)
                with patch.object(Actor,'actor',actor),patch('rua_r06.watch.advise',side_effect=advice):
                    s.actor('q','gripper',dict(command='close'))
                self.assertEqual(s.writes,1)
                self.assertFalse(s.events[-1][1]['projected'])
                if mutation=='extra':self.assertEqual(s.extra['content'],'existing physical evidence')
                else:self.assertFalse(hasattr(s,'extra'))

    def test_reader_failure_never_reexecutes_actor(self):
        with tempfile.TemporaryDirectory() as d:
            s=Session()
            s.events=[]
            s.arm=SimpleNamespace(run=Path(d))
            with patch('rua_r06.watch.advise',side_effect=RuntimeError('reader lost')):
                with self.assertRaisesRegex(RuntimeError,'reader lost'):
                    s.actor('q','gripper',dict(command='close'))
            self.assertEqual(s.writes,1)
            self.assertEqual(s.events[-1][0],'watch_failed')
            self.assertFalse(hasattr(s,'extra'))


class Timing(unittest.TestCase):
    def test_first_unambiguous_scheduled_frame(self):
        from rua_r06.watch import review_step
        for start in range(10,65):
            for mode in ('live','serial'):
                self.assertEqual(review_step(start,mode),(start//5+2)*5)
                first=review_step(start,'early-'+mode)
                self.assertEqual(first%5,0)
                self.assertTrue(start+1 < first <= start+6)
        with self.assertRaises(ValueError):
            review_step(10,'invalid')


class Detached(unittest.TestCase):
    def test_receipt_precedes_advice_and_only_explicit_read_gets_it(self):
        from rua_r05.duplex import DuplexSession
        for failed in (False,True):
            with tempfile.TemporaryDirectory() as d:
                s=Session()
                s.events=[];s.seen=set();s.source='test'
                s.arm=SimpleNamespace(run=Path(d))
                s.failed=failed
                s.review_mode='early-pull'
                gate=Event()
                def delayed(*args):
                    if not gate.wait(3):raise RuntimeError('joined reader')
                    return dict(status='advice',text='delayed')
                with patch('rua_r06.watch.advise',side_effect=delayed):
                    try:
                        s.actor('q','gripper',dict(command='close'))
                        ref,=s.review_jobs
                        self.assertEqual(hasattr(s,'extra'),not failed)
                        self.assertEqual(s.writes,1)
                        self.assertEqual(DuplexSession.actor(s,'a','read_review',dict(reference=ref))['review']['status'],'pending')
                    finally:
                        gate.set()
                        s.review_pool.shutdown(wait=True)
                    s.active_task_event='other'
                    r=DuplexSession.actor(s,'b','read_review',dict(reference=ref))['review']
                    self.assertEqual((r['task'],r['text']),('a','delayed'))
                    self.assertEqual(s.writes,1)
                    self.assertEqual(s.unknown,failed)


class FrameOnly(unittest.TestCase):
    def test_same_images_no_model_call(self):
        from rua_r06.watch import advise
        from rua_r05.duplex import MotionWindow
        import numpy as np, time
        with tempfile.TemporaryDirectory() as t, patch('rua_r06.watch.request') as model:
            root=Path(t)
            w=MotionWindow()
            pixels=np.arange(384*384*3,dtype=np.uint8).reshape(384,384,3)
            fields=dict(capture_ns=time.monotonic_ns(),step=15,time=.75,
                        eef=np.zeros(3),velocity=np.zeros(3),quat=np.ones(4),jaw=np.zeros(2))
            for c in ('agentview','robot0_eye_in_hand'):
                fields.update({c:pixels,c+'_K':np.eye(3),c+'_T':np.eye(4),c+'_z':np.ones((384,384))})
            np.savez(root/'r05-frame-15.npz',**fields)
            live=advise(root,root,11,'task','id','frame-live',w)
            w.finish()
            serial=advise(root,root,11,'task','id','frame-serial',w)
            self.assertEqual(live['frame'],serial['frame'])
            self.assertLess(live['ready_ns'],w.returned_ns)
            self.assertGreater(serial['received_ns'],w.returned_ns)
            self.assertEqual(advise(root,root,15,'task','id','frame-serial',w)['status'],'no_target_frame')
            model.assert_not_called()

    def test_no_projection_on_unknown(self):
        for failed in (False,True):
            with tempfile.TemporaryDirectory() as d:
                s=Session()
                s.review_mode='frame-live'
                s.arm=SimpleNamespace(run=Path(d))
                s.failed=failed
                s.events=[]
                def reader(*args):
                    return dict(status='frame',frame=dict(role='user',content=[]),
                                capture_ns=args[-1].started_ns)
                with patch('rua_r06.watch.advise',side_effect=reader):
                    s.actor('q','gripper',dict(command='close'))
                self.assertEqual(s.writes,1)
                self.assertEqual(hasattr(s,'extra'),not failed)
                self.assertNotIn('frame',s.events[-1][1])
