import unittest
from unittest.mock import patch
from types import SimpleNamespace
from rua_r06.latest import Latest, prepare
from rua_r05.duplex import MotionWindow


class Base:
    diagnostic=unknown=readonly=False
    active_task_event='task'
    arm=SimpleNamespace(run=None)
    log=SimpleNamespace(inflight=False)
    review_mode='latest-live'
    calls=0
    extra=None
    def current(self):return {'steps':10 if self.calls else 4}
    def event(self,kind,**kw):self.row=(kind,kw)
    def actor(self,*args):
        self.calls+=1
        self.change(self)
        return dict(status='motion_completed',execution='e')


class Session(Latest,Base):pass


class Tests(unittest.TestCase):
    def test_delivery_and_isolation(self):
        for key,value in [('active_task_event','new'),('readonly',True),('diagnostic',True),
                          ('unknown',True),('extra','explicit'),('unknown',False)]:
            s=Session()
            s.change=lambda x:setattr(x,key,value)
            def frame(root,start,w,serial):
                return 'auto',[dict(capture_ns=w.started_ns,step=10)],[5,10]
            with patch('rua_r06.latest.prepare',side_effect=frame):
                s.actor('cid','move',{})
            self.assertEqual(s.calls,1)
            self.assertEqual(s.row[1]['projected'],not value)
            self.assertEqual(s.extra,('explicit' if key=='extra' else None) if value else 'auto')

    def test_error_no_replay_and_explicit_priority(self):
        for explicit in (True,False):
            s=Session()
            s.change=lambda x:None
            s.pending_review=explicit
            with patch('rua_r06.latest.prepare',side_effect=OSError) as f:
                self.assertEqual(s.actor('q','execute_plan',{})['execution'],'e')
            self.assertEqual(f.call_count,0 if explicit else 1)
            self.assertEqual(s.calls,1)
            self.assertIsNone(s.extra)

    def test_last_and_empty(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            w=MotionWindow()
            w.finish()
            self.assertEqual(prepare(root,1,w,True),(None,[],[]))
            for n in (5,10): (root/f'r05-frame-{n}.npz').touch()
            def src(path,run):
                return dict(run=run,body='Panda',step=int(path.stem[10:]),evidence='x',
                            capture_ns=w.started_ns+int(path.stem[10:]),received_ns=w.returned_ns+1000)
            with patch('rua_r06.stream.read_live',side_effect=src),patch('rua_r06.latest.render',return_value={'content':[{'text':''}]}):
                image,stages,seen=prepare(root,1,w,True)
                self.assertEqual(seen,[5,10])
                self.assertEqual([x['step'] for x in stages],[10])
                self.assertIn('step 10',image['content'][0]['text'])
