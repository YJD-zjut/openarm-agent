import unittest
from r04a_watch import decode, path
from pathlib import Path

class Requests(unittest.TestCase):
    def test_read_never_commits(self):
        self.assertEqual(decode(('c','review_at',dict(step=20,pending_m=[-.03,0,0]))),
                         ('review',dict(step=20,pending=[-.03,0,0])))
        self.assertEqual(decode(('c','cancel_transfer',{})),('cancel',None))
        self.assertEqual(decode(None),('abstain',None))
        self.assertEqual(path(Path('.'),75).name,'tap.npz')
    def test_no_silent_commit(self):
        for name,args in [('review_at',{'step':19}),('review_at',{'step':20.}),
                          ('review_at',{'step':81,'pending_m':[1,2,False]}),
                          ('shift_world',{'delta_m':[0,float('nan'),1]}),
                          ('cancel_transfer',{'delta_m':[1,0,0]}),('move',{})]:
            self.assertRaises(ValueError,decode,('c',name,args))
    def test_revision_and_cancel(self):
        from unittest.mock import patch
        from r04a_watch import respond
        def req(turn,step,name,a):
            return dict(call=(str(turn),name,a),source=dict(step=step),epoch=turn,ready_ns=turn)
        start=req(1,10,'review_at',dict(step=20,pending_m=[-.03,0,0]))
        amend=req(2,20,'review_at',dict(step=75,pending_m=[.03,0,0]))
        cancel=req(3,75,'cancel_transfer',{})
        with patch('r04a_watch.decide',side_effect=[amend,cancel]) as model:
            end=respond(None,start)
        self.assertEqual(end['disposition'],'cancel')
        self.assertEqual(end['pending'],[.03,0,0])
        self.assertEqual(end['history'][1]['prior'],[-.03,0,0])
        self.assertEqual(model.call_count,2)

    def test_no_forced_review(self):
        from r04a_watch import respond
        p=dict(call=('a','shift_world',dict(delta_m=[-.03,0,0])),source=dict(step=10),epoch=1,ready_ns=1)
        self.assertEqual(respond(None,p)['disposition'],'shift')
