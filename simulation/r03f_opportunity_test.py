import unittest,json
from r03f_opportunity import Continued,WindowEnd,EXTRA,PARENT,events,root,audit
from r03f_agent import OLD
from unittest.mock import patch

class Window(unittest.TestCase):
    def test_parent(self):
        e=events(PARENT)
        w=json.loads((root/PARENT/'21.wire.refs').read_bytes())
        self.assertFalse(w.get('tools'))
        r=[x for x in e if x['kind']=='receipt'][-1]
        m,=[m for m in w['messages'] if m.get('tool_call_id')==r['call_id']]
        self.assertEqual(json.loads(m['content'])['physical_feedback']['stop'],'contact_candidate')
        self.assertEqual(len(audit(PARENT)['turns']),21)
    def test_slots(self):
        s=object.__new__(Continued)
        s.__dict__.update(prior=[None,dict(role='user',content='task')],prior_cost=0,final_receipt='last')
        def call(n):
            return Continued.prepare_context(s,dict(messages=[dict(role='system',content=OLD),s.prior[1],dict(role='user')]+[dict(role='assistant')]*n),0)
        with self.assertRaises(WindowEnd):call(EXTRA)
        with patch('r03f_opportunity.Agent.prepare_context',side_effect=lambda p,n:dict(messages=[dict(content='missing')])):
            with self.assertRaises(ValueError):call(0)
