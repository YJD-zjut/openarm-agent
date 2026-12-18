import unittest
from r03f_duration import project,summarize
from r03c_terminal import scoped
from r03f_evidence import events,root
import json

class Duration(unittest.TestCase):
    def test_archive(self):
        actual=missing=unknown=0
        for i in range(1,35):
            tag=f'FS{i:02d}'
            w={x['receipt']['execution']:x for x in map(json.loads,(root/tag/'control/audit.jsonl').read_bytes().splitlines())}
            for e in events(tag):
                if e['kind']!='receipt' or 'physical_feedback' not in e['result']:continue
                r=e['result']
                if r['physical_feedback']['stop']=='unknown':
                    unknown+=1
                    self.assertIs(project(r),r)
                    continue
                out=summarize(r)
                x=w[r['execution']]
                self.assertEqual(out['step_scope']['this_dispatch'],x['end']-x['start'])
                if r['step_scope']['this_dispatch'] is None:missing+=1
                else:self.assertEqual(out,r)
                actual+=1
        self.assertEqual((actual,missing,unknown),(219,103,2))

    def test_inconsistent(self):
        p=dict(start_step=10,end_step=13,actual_steps=3,stop='motion_completed')
        r=dict(status='motion_completed',execution='a',body=dict(status='confirmed',steps=13),steps=13,physical_feedback=p)
        self.assertEqual(project(r)['actual_steps'],3)
        for x in (dict(r,status='unknown'),dict(r,steps=14),dict(r,actual_steps=5),
                  dict(r,body=dict(status='unknown',steps=13)),dict(r,physical_feedback=dict(p,actual_steps=True)),
                  dict(r,physical_feedback=dict(p,stop='unknown')),dict(r,physical_feedback=dict(p,start_step=4))):
            self.assertIs(project(x),x)
