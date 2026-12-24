import unittest
from rua_r06.stream import Inbox


def frame(n):
    return dict(run='trial',body='Panda',step=n,capture_ns=n*10,received_ns=n*10+2,evidence=str(n))


class TestInbox(unittest.TestCase):
    def setUp(self):
        self.events=[]
        self.q=Inbox('trial','Panda',lambda k,**a:self.events.append((k,a)))

    def test_explicit_and_active_survive(self):
        q=self.q
        q.submit(frame(1))
        a=q.take()
        q.submit(frame(2))
        q.submit(frame(1),request='look back')
        q.submit(frame(3))
        self.assertIsNone(q.take())
        self.assertEqual(a['source']['step'],1)
        q.finish(a['seq'],'read')
        b=q.take()
        self.assertEqual(b['request'],'look back')
        q.finish(b['seq'],'read')
        self.assertEqual(q.take()['source']['step'],3)
        self.assertIn(('replaced',dict(seq=2,by=4)),self.events)

    def test_order(self):
        q=self.q
        q.submit(frame(5))
        for x in (frame(5),frame(1),dict(frame(6),capture_ns=49)):
            self.assertEqual(q.submit(x),'stale')
        self.assertEqual(q.take()['source']['step'],5)
        with self.assertRaises(ValueError):q.finish(2,'wrong')
        q.finish(1,'done')
        with self.assertRaises(ValueError):q.finish(1,'duplicate')
        self.assertIsNone(q.take())

    def test_foreign(self):
        for patch in (dict(body='other'),dict(run='foreign'),dict(received_ns=1),dict(evidence='')):
            with self.assertRaises(ValueError):self.q.submit(dict(frame(1),**patch))
        self.assertIsNone(self.q.take())
