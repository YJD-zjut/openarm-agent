import unittest
from concurrent.futures import Future
from types import SimpleNamespace as Obj
from pathlib import Path
from rua_r05.duplex import MotionWindow
from rua_r07.paired import Offer,eligible


class Pair(unittest.TestCase):
    def test_same_wire_unfinished_result_never_waited(self):
        sent=[]
        for mode in ('latest-during','latest-after'):
            window=MotionWindow()
            def submit(fn,path,data,wire):
                sent.append((window.is_set(),wire))
                return Future()
            x=Offer(mode,Path('.'),'goal','test','cid',Obj(submit=submit))
            image={'content':[{'type':'text','text':'a'}]}
            x.sample_once(dict(step=8),image)
            x.sample_once(dict(step=9),{})
            window.finish()
            actor=Obj(event=lambda *a,**kw:None,review_jobs={})
            x.returned(actor,window,True,image)
            self.assertFalse(actor.review_jobs[x.ref].done())
            self.assertEqual(len(image['content']),2)
            self.assertEqual(len(sent[-1][1]['messages'][-1]['content']),1)
        self.assertEqual([f for f,_ in sent],[False,True])
        self.assertEqual(sent[0][1],sent[1][1])

    def test_no_authority(self):
        state=dict(status='confirmed',locked=False,contact_checks=dict(empty=False,supported=False,opposed_recent=True))
        self.assertTrue(eligible('latest-after',state,False))
        self.assertFalse(eligible('latest-live',state,False))
        self.assertFalse(eligible('latest-after',dict(state,locked=True),False))
        self.assertFalse(eligible('latest-after',state,True))
        self.assertFalse(eligible('latest-after',dict(state,contact_checks={}),False))
