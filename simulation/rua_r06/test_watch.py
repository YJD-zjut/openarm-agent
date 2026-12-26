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
