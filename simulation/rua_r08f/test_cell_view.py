"""Public receipt projections. No motion or generation."""
from copy import deepcopy
import json
from unittest import TestCase

from .cell_view import project
from .desktop import hashes


class Notebook(TestCase):
    def setUp(self):
        a=dict(snapshot_id='s',clock=dict(sample_s=.4),sample='a'*100)
        z=dict(snapshot_id='t',clock=dict(sample_s=.5),sample='b'*100)
        self.refs={'c':a,'d':z}
        self.hist=[]
        for p,k in [('A','c'),('B','d')]:
            r=self.refs[k]
            v=dict(status='program_returned',components=[dict(id=k,tool='get_robot_snapshot',result=r,images=2)],
                   output=dict(result=deepcopy(r)))
            self.refs[p]=v
            self.hist.extend([dict(role='assistant',tool_calls=[dict(id=p,function=dict(name='workspace'))]),
                 dict(role='tool',tool_call_id=p,content=json.dumps(v)),dict(role='user',content=[
                 t for name in ('d415','d435') for t in [dict(type='text',text=name),
                 dict(type='image_url',image_url=dict(url='data:image/png;base64,QQ=='))]])])

    def test_only_obsolete_image_indexed(self):
        before=deepcopy((self.hist,self.refs))
        out=project(self.hist,self.refs)
        self.assertEqual((self.hist,self.refs),before)
        self.assertEqual(hashes(out),hashes(self.hist)[-2:])
        self.assertIn('review_snapshot(snapshot_id=s',out[2]['content'])
        self.assertEqual(out[-1],self.hist[-1])
        self.assertEqual(json.loads(out[-2]['content'])['output'],dict(result_equals_full_receipt='d'))
        self.assertEqual(out[-3],self.hist[-3])

    def test_do_not_fold_different_value(self):
        r=self.refs['B']
        r['output']['result']['clock']['sample_s']=.6
        self.hist[-2]['content']=json.dumps(r)
        got=json.loads(project(self.hist,self.refs)[-2]['content'])
        self.assertEqual(got['output'],r['output'])

    def test_no_projection_on_incomplete_or_ambiguous(self):
        for k in ('partial','execution_unknown','halted','mismatch','recall','missing'):
            h,refs=deepcopy((self.hist,self.refs))
            if k=='mismatch':
                refs['d']=dict(refs['d'],sample='modified')
            elif k=='missing':
                del refs['d']
            elif k=='recall':
                refs['B']['components'][0]['tool']='review_snapshot'
            else:
                refs['d'][k]=True
            h[-2]['content']=json.dumps(refs['B'])
            self.assertEqual(project(h,refs)[-2:],h[-2:])
            self.assertEqual(hashes(project(h,refs)),hashes(h))

    def test_never_discard_unbound_pictures(self):
        self.hist[2]['content'][0]['text']='other'
        self.assertEqual(hashes(project(self.hist,self.refs)),hashes(self.hist))
        self.hist[2]['content'][0]['text']='d415'
        self.hist[0]['tool_calls'].append(dict(id='new',function=dict(name='get_robot_state')))
        self.assertEqual(hashes(project(self.hist,self.refs)),hashes(self.hist))
