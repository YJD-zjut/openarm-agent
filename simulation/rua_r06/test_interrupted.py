import unittest
from rua_r06.interrupted import project


class Projection(unittest.TestCase):
    def test_receipt(self):
        w=dict(messages=[dict(role='system',content='base'),dict(role='user',content='q')],
               tools=[dict(function=dict(name=n)) for n in ('last_receipt','past_view')])
        r=dict(execution='a'*32+'/7',status='interrupted',reason='contact_latch',stage='partial',
               steps=77,body=dict(status='confirmed',locked=True,steps=77),text='INJECT')
        e=dict(kind='isolated',receipt=r,physical_stop='not established')
        x=project(w,e)
        self.assertIsNot(x,w)
        self.assertNotIn('INJECT',str(x))
        self.assertIs(project(x,e),x)
        self.assertEqual(x['messages'][1:],w['messages'][1:])
        for k,v in [('execution',r['execution']+'\nINJECT'),('steps',76),('status','unknown'),
                    ('reason','INJECT'),('body',dict(r['body'],locked=False))]:
            self.assertIs(project(w,dict(e,receipt=dict(r,**{k:v}))),w)
        w['tools'].append(dict(function=dict(name='move')))
        self.assertIs(project(w,e),w)
