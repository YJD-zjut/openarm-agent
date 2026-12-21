from copy import deepcopy
import unittest
from r04a_scope import scoped
from r03f_evidence import events


class Scope(unittest.TestCase):
    def test_real_s84(self):
        src=[e['result'] for e in events('R04S84') if e['kind']=='receipt' and e['result'].get('components')]
        original=deepcopy(src)
        out=[scoped(r) for r in src]
        self.assertEqual([x['composition']['execution_summary'] for x in out],
                         ['partial','reported_motion_completed','unknown'])
        self.assertEqual(out[1]['status'],'read')
        self.assertEqual(len(out[1]['composition']['execution_ids']),2)
        self.assertEqual(src,original)
        self.assertEqual(scoped(dict(src[1],status='interrupted'))['composition']['execution_summary'],'interrupted')

    def test_no_motion(self):
        for r in (dict(status='read',components=[dict(tool='surface_point',call_id='x',status='read')]),
                  dict(status='unknown',output={'error':'unsafe concurrent actions'}),
                  dict(status='partial',components=[dict(execution='a')])):
            self.assertIs(scoped(r),r)
        result=scoped(dict(status='not_started',components=[],output={'error':'unsafe concurrent actions'}))
        self.assertFalse(result['batch_feedback']['dispatched'])

    def test_real_scope_before_parent_projection(self):
        from r04_workspace import Workspace
        from unittest.mock import patch
        from r04a_scope import Feedback
        with patch.object(Workspace,'feedback',side_effect=lambda cid,r:r):
            s=object.__new__(Feedback)
            a=dict(call_id='a',tool='gripper',execution='dispatch',status='motion_completed')
            read=dict(call_id='b',tool='observe',execution=None,status='read')
            raw=dict(status='read',components=[a,read],output={'result':0})
            out=s.feedback('parent',raw)
            self.assertEqual(out['composition']['last_child_status'],'read')
            self.assertEqual(out['composition']['execution_ids'],['dispatch'])
            self.assertEqual(s.feedback('parent',dict(raw,output={'error':'stopped'}))['composition']['execution_summary'],'partial')
            self.assertNotIn('composition',raw)
