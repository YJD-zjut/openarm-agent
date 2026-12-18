import unittest,json
from unittest.mock import Mock,patch
from r03d_experience import Experience,Gap

class History(unittest.TestCase):
    def test_bound(self):
        s=object.__new__(Experience)
        s.variant='conditional'
        s.seen=set()
        s.unknown=s.diagnostic=False
        s.log=Mock(inflight=None)
        s.source='model'
        s.current=lambda:dict(id='same')
        with patch.object(Gap,'feedback',lambda _,cid,r:r):
            v=s.actor('read1','closure_history',{})
            self.assertEqual(len(v['prior_transitions']),5)
            self.assertNotIn('xyz',json.dumps(v))
            self.assertNotIn('verdict',json.dumps(v))
            self.assertNotIn('prior_transitions',s.actor('bad','closure_history',dict(x=1)))
            with self.assertRaises(RuntimeError):s.actor('read1','closure_history',{})
            s.unknown=True
            with self.assertRaises(RuntimeError):s.actor('new','closure_history',{})
            other=dict(historical=True,records=[],status='read',scope='other')
            self.assertIs(s.feedback('new',other),other)
