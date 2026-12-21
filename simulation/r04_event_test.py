import unittest
from r04_event import tap, review


class Link(unittest.TestCase):
    def test_link(self):
        run='11871ad4ee2f47ea957915665a716703'
        a=tap(f'r02_h_review/{run}/tap.npz',run)
        self.assertEqual(a['evidence'],'sha256:0caeaa41f7e608bfa30618f5db21c63e0786418d4969feabd61d46cd2289e675')
        self.assertEqual((a['step'],len(a['views']),a['received_ns']),(16,2,None))
        p=dict(a,evidence='earlier',status='pending',depends=['cue'],capture_ns=a['capture_ns']-1)
        change={'cue':'changed'}
        for ns in (float('nan'),None,True,-1):
            self.assertEqual(review(p,dict(a,capture_ns=ns),change),'unknown')
        self.assertEqual(review(dict(p,evidence=a['evidence']),a,change),'unknown')
        self.assertEqual(review(p,a,change),'reconsider')
        self.assertEqual(review(p,a,dict(cue='stable',other='changed')),'consistent')
        self.assertEqual(review(p,a,{}),'unknown')
        self.assertEqual(review(p,dict(a,run='other'),change),'unrelated')
        self.assertEqual(review(p,p,change),'not_newer')
        self.assertEqual(review(dict(p,status='executed'),a,change),'preserve_record')
