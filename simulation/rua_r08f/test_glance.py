"""No model or integration. Replay an already sealed tool exchange."""
from copy import deepcopy
from pathlib import Path
import json
from unittest import TestCase
from unittest.mock import patch
from .glance import enrich
from .desktop import hashes,local_actor
from rua_r08m.foundation.signals import recall


class TestGlance(TestCase):
    def setUp(self):
        detail=json.loads(Path('rua_r08f/OF133/report.json').read_text())
        self.d=Path('runs')/detail['run']
        self.receipts={c['id']:c['result'] for c in json.loads((self.d/'events.json').read_text())['calls']}
        self.ms=json.loads((self.d/'4.request.json').read_text())['messages']
        self.cid=detail['operations'][0]['cid']

    def test_originals_only_no_lingering_or_answer(self):
        messages=deepcopy(self.ms)
        out,added=enrich(self.d,self.ms,self.receipts)
        self.assertEqual(self.ms,messages)
        self.assertEqual(out[:-1],messages[:-1])
        self.assertEqual(len(added),2)
        self.assertEqual(out[-1]['content'][:4],messages[-1]['content'][:4])
        self.assertEqual(out[-1]['content'][-4:],messages[-1]['content'][-4:])
        self.assertEqual([recall(self.d,k,'d415')['sim_s'] for k in added],[4.45,5.7])
        self.assertEqual(hashes(out)[-4:-2],hashes([dict(content=recall(
                         self.d,k,'d415')['_images']) for k in added]))
        nxt=json.loads((self.d/'5.request.json').read_text())['messages']
        self.assertEqual(enrich(self.d,nxt,self.receipts),(nxt,[]))

    def test_no_reinterpretation(self):
        m=self.ms[-2]
        v=json.loads(m['content'])
        for key,value in [('status','unknown'),('partial',True),('attempt_id','unrelated'),
                          ('execution_unknown',True),('halted',True)]:
            with self.subTest(key=key):
                m['content']=json.dumps(dict(v,**{key:value}))
                self.assertEqual(enrich(self.d,self.ms,self.receipts),(self.ms,[]))
        m['content']=json.dumps(v)
        with patch('rua_r08f.glance.recall',return_value=dict(attempt_id='wrong')),self.assertRaises(ValueError):
            enrich(self.d,self.ms,self.receipts)
        v['sequence']['samples'][1][1]='123'
        m['content']=json.dumps(v)
        with self.assertRaises(ValueError):
            enrich(self.d,self.ms,self.receipts)

    def test_capabilities_unchanged(self):
        for mode in ('live','samples','serial'):
            for ws in ('off','offer'):
                a,b=[local_actor(mode,k,'seeded','later-pulse',workspace=ws) for k in ('glance','journal')]
                self.assertEqual((a.setup(),a.system,a.writes,a.initial_context),
                                 (b.setup(),b.system,b.writes,b.initial_context))
