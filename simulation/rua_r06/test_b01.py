"""Secondary return-file loss must never mask the single primary write."""
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from pathlib import Path
from unittest.mock import patch
from rua_r06m import motion_review as mr


class Writer:
    writes={'act'}
    profile='test'
    def call(self,s,name,command,events):
        s.ops.append(dict(s.result) if isinstance(s.result,dict) else {})
        if s.result=='raise':
            raise LookupError('writer')
        return s.result


class Candidate(mr.MotionReview,Writer):pass


class Return(unittest.TestCase):
    def test_return_failure(self):
        def lose(path,value):
            if path.name=='return.json':raise OSError('archive')
        def observe(root,folder,start,done,client):
            if start['mode']=='serial':
                self.assertTrue(done.wait(1))
                self.assertFalse(done.confirmed)
            return dict(status='unavailable')
        for mode in ('overlap','serial'):
            for result in ('raise',dict(status='unknown',execution_unknown=True),dict(tool='act',operation_number=1,status='completed',attempt_id='a')):
                with self.subTest(mode=mode,result=result), TemporaryDirectory() as d, patch.object(mr,'save',lose),patch.object(mr,'review',observe):
                    (Path(d)/'stream.jsonl').touch()
                    sim=NS(run=Path(d),locked=False,ops=[],d=NS(time=0),result=result,
                           stream=NS(reference='q'),watch_views=['d415'])
                    actor=Candidate(review_client=lambda x:None,review_mode=mode)
                    events={}
                    def call():
                        return actor.call(sim,'act',dict(during_motion=dict(reference='q',question='visible?')),events)
                    if result=='raise':
                        with self.assertRaisesRegex(LookupError,'writer'):call()
                    else:
                        got=call()
                        self.assertEqual(got.pop('motion_review')['status'],'review_archive_error')
                        self.assertEqual(got,result)
                        self.assertEqual(events['motion_reviews'][0]['archive_error'],'OSError')
                    self.assertEqual(len(sim.ops),1)
