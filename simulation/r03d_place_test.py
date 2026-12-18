"""Archive-only attribution and tool access checks."""
import unittest
from r03d_place import Place
from r03d_place_score import score

class Check(unittest.TestCase):
    def test_scope(self):
        s=object.__new__(Place)
        s.variant='conditional'
        s.readonly=False
        s.diagnostic=None
        name='lower_until_support'
        def offered():return [x['function']['name'] for x in s.model_tools].count(name)
        self.assertEqual(offered(),1)
        def check(names):
            calls=[dict(type='function',id=str(k),function=dict(name=n,arguments='{}')) for k,n in enumerate(names)]
            return s.parse_calls(dict(message=dict(tool_calls=calls),finish_reason='tool_calls'),None,spatial=True)
        self.assertEqual(check([name])[0][1],name)
        for nxt in ('gripper','observe',name):
            self.assertEqual([v[1] for v in check([name,nxt])],['invalid_batch']*2)
        s.readonly=True
        self.assertFalse(offered())
        s.readonly=False
        s.diagnostic={'receipt':{}}
        self.assertFalse(offered())

    def test_distinct_outcomes(self):
        self.assertIsNone(score('D16')['verified'])
        same=score('D17')
        self.assertTrue(same['supported'] and same['short_observation'])
        self.assertFalse(same['verified'])
        self.assertTrue(score('D18')['verified'])
