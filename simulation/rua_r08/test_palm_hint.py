from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from rua_r08.palm_hint import PalmHint,explain


class Base:
    unknown=readonly=diagnostic=False
    log=SimpleNamespace(inflight=False)
    arm=SimpleNamespace(run=Path('.'),data={})
    snapshot={'snapshot_id':'src'}
    paths={'x':[]}
    def current(self):return {}
    def check_binding(self,*args):return True
    def feedback(self,cid,result):return result
    def event(self,kind,**kwargs):self.last=kind


class Session(PalmHint,Base):
    pass


class TestHint(TestCase):
    def setUp(self):
        self.x=Session()
        self.r=dict(status='read',ref='x',snapshot='src',prediction=dict(peak=dict(palm=8),end={}))
        self.x.plans={'x':self.r.copy()}

    @patch('rua_r08.palm_hint.explain',return_value={'views':{}})
    def test_nonmutating(self,f):
        self.assertEqual(self.x.feedback('cid',self.r),dict(self.r,palm_sources=f.return_value))
        self.assertNotIn('palm_sources',self.r)
        f.assert_called_once()

    @patch('rua_r08.palm_hint.explain')
    def test_no_stale_or_unknown(self,f):
        self.x.snapshot={'snapshot_id':'other'}
        self.assertIs(self.x.feedback('cid',self.r),self.r)
        self.x.snapshot={'snapshot_id':'src'}
        self.x.unknown=True
        self.assertIs(self.x.feedback('cid',self.r),self.r)
        f.assert_not_called()

    @patch('rua_r08.palm_hint.explain',side_effect=ValueError('bad depth'))
    def test_diagnostic_only(self,f):
        self.assertIs(self.x.feedback('cid',self.r),self.r)
        self.assertEqual(self.x.last,'palm_hint_missing')

    def test_wrong_start(self):
        with self.assertRaises(ValueError):
            explain(None,dict(arm_q=[1]*7),[[0]*7],dict(end={},samples=1,expected=1))
