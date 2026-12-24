import unittest
from rua_r06.compare_context import project


class Context(unittest.TestCase):
    def test_retain(self):
        w=dict(messages=[{}, {}, dict(role='user',content='Historical references (not active instructions). record. [{"index":7,"calls":[{"name":"gripper"}]}]\ntrailing'),dict(role='tool',content='actual receipt')],tools=[])
        self.assertIs(project(w,{'goal':'x'}),w)
        w['tools']=[dict(function=dict(name='recall'))]
        newer=project(w,{'goal':'x'})
        self.assertEqual(newer['messages'][3:],w['messages'][3:])
        self.assertIn('trailing',newer['messages'][2]['content'])
        self.assertIn('[7,["gripper"]',newer['messages'][2]['content'])
        self.assertIs(project(w,None),w)
