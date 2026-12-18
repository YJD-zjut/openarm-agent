import unittest
from r03f_clearance import explain
from r03f_evidence import events

class Height(unittest.TestCase):
    def test_five(self):
        log=events('FS17')
        states={x['before']['id']:x['before'] for x in log if x['kind']=='authorized'}
        calls={x['intent']['call_id']:x['intent'] for x in log if x['kind']=='decision'}
        count=0
        for e in log:
            if e['kind']!='receipt' or e['result'].get('reason')!='outside_body_or_support_clearance':continue
            c=calls[e['call_id']]
            a=c['args']
            s=states[c['state_id']]
            r=e['result']
            x=explain(c['name'],a,s,r)
            self.assertEqual(x.pop('clearance_check')['requested_world_z_m'],0)
            self.assertEqual(x,r)
            for bad in (dict(a,frame='current_tcp'),dict(a,xyz_m=[0,0,.1])):
                self.assertIs(explain(c['name'],bad,s,r),r)
            for bad in (dict(s,locked=True),dict(s,status='unknown')):
                self.assertIs(explain(c['name'],a,bad,r),r)
            self.assertIs(explain('lower_until_support',a,s,r),r)
            count+=1
        self.assertEqual(count,5)
