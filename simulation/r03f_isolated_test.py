"""Replay the actual FS16 ledger transition. No body, model or simulated time."""
import unittest,json,tempfile
from pathlib import Path
from harness01.ledger import Episode
from r03f_agent import Agent
from r03f_evidence import root,events

class TestIsolated(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        e=Episode(d.name,body='Panda.sim',policy='test',capability='F')
        self.addCleanup(e.file.close)
        s=self.session=object.__new__(Agent)
        s.log=e
        s.seen=set()
        s.source='self'
        s.history=[]
        s.unknown=True
        s.diagnostic=None
        real=events('FS16')
        original=next(x['receipt'] for x in real if x['kind']=='isolated')
        key=e.decide(e.observe('before',['test'],106),'self',dict(name='lower_until_support'))
        ex=e.begin(key,0)
        e.finish(ex,dict(status='unknown'))
        s.isolate(dict(original,execution=ex))
        self.assertIsNone(e.obs)
        self.assertTrue(e.locked)
    def test_historical(self):
        s=self.session
        r=json.loads((root/'FS16/17.response').read_bytes())
        c,=r['choices'][0]['message']['tool_calls']
        out=s.actor(c['id'],c['function']['name'],json.loads(c['function']['arguments']))
        self.assertTrue(out['historical'])
        self.assertEqual(out['record']['receipt']['status'],'unknown')
        with self.assertRaises(RuntimeError):s.actor(c['id'],'last_receipt',{})
        s.history=[dict(role='user',content=[dict(type='text',text='{"snapshot": {}}'),
                     dict(type='image_url'),dict(type='image_url')])]
        self.assertTrue(s.actor('prior','past_view',dict(index=0))['historical'])
        self.assertTrue(s.extra['content'][0]['text'].startswith('Historical only.'))
        for name in ['observe','move','gripper','workspace','maintain_pose']:
            self.assertEqual(s.actor('bad'+name,name,{})['status'],'not_started')
        self.assertIsNone(s.log.obs)
        self.assertTrue(s.log.locked)
        self.assertFalse(s.log.pending)
        with self.assertRaises(ValueError):s.log.begin('prior',0)
        with self.assertRaises(ValueError):s.log.decide(None,'self',{})
