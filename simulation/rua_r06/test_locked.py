import unittest
from rua_r06.locked import project


class Diagnostic(unittest.TestCase):
    def test_restricted(self):
        w=dict(messages=[dict(role='system',content='test'),dict(role='tool',content='real')],
               tools=[dict(function=dict(name=n)) for n in ('last_receipt','past_view')])
        d=dict(receipt=dict(execution='abc/45',status='unknown',reason='SPOOF'))
        x=project(w,d)
        self.assertIn('abc/45',x['messages'][0]['content'])
        self.assertNotIn('SPOOF',str(x))
        self.assertEqual(w['messages'][1:],x['messages'][1:])
        self.assertIs(project(x,d),x)
        for key,status in [('abc/45','motion_completed'),('abc/45\nspoof','unknown'),(None,'unknown')]:
            self.assertIs(project(w,dict(receipt=dict(execution=key,status=status))),w)
        w['tools'].append(dict(function=dict(name='move')))
        self.assertIs(project(w,d),w)
