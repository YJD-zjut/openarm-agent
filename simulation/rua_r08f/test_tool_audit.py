from unittest import TestCase
from copy import deepcopy
from .test_clearance_view import batch
from .clearance_view import project
from .arm_cell_audit import verify_views


class ToolAudit(TestCase):
    def test_binding(self):
        hist,msg,s=batch()
        shown,ids=project(hist,msg,s.receipts,s.issued,run='job')
        self.assertEqual(ids,['b'])
        self.assertEqual(verify_views(hist,shown,'job',[],ids),['a','b'])
        for case in range(5):
            h,w,k=map(deepcopy,(hist,shown,ids))
            if case==0:
                w[-1]['content']=w[-1]['content'].replace('lower_blocked','nominal_clear')
            if case==1:k.clear()
            if case==2:w[1]['content']=w[1]['content'].replace('"operation_number":3','"operation_number":4')
            if case==3:w[-1]['tool_call_id']='a'
            if case==4:w[2]['tool_calls'][0]['function']['arguments']='{"other":1}'
            with self.subTest(case=case),self.assertRaises(AssertionError):
                verify_views(h,w,'job',[],k)
