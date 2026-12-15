from harness01.readers import Reader
from threading import Event
from unittest import TestCase,main
class Checks(TestCase):
    def setUp(self):
        self.r=r=Reader()
        self.addCleanup(r.close)
        r.update(task='a',target='x',background='s')
        self.names=('task','target')
    def test_local(self):
        r=self.r
        k=r.submit(self.names,int,42)
        r.update(background='new')
        self.assertEqual(r.receive(k,2),('proposal',42))
        with self.assertRaises(KeyError):r.receive(k)
    def test_reverted(self):
        r=self.r
        k=r.submit(self.names,int,42)
        r.update(target='y');r.update(target='x')
        self.assertEqual(r.receive(k,2),('stale',None))
    def test_inflight(self):
        r=self.r
        start,release=Event(),Event()
        k=r.submit(self.names,lambda:(start.set(),release.wait(3)))
        self.assertTrue(start.wait(1))
        self.assertEqual(r.receive(k)[0],'pending')
        q=r.submit(self.names,int,4)
        with self.assertRaises(BufferError):r.submit(self.names,int,5)
        self.assertTrue(r.cancel(q))
        self.assertFalse(r.cancel(k))
        self.assertEqual(r.receive(k)[0],'draining')
        release.set()
        r.jobs[k].result(2)
        for t in (k,q):self.assertEqual(r.receive(t),('cancelled',None))
    def test_foreign(self):
        r=self.r
        other=Reader();self.addCleanup(other.close)
        k=r.submit(self.names,int,'bad')
        with self.assertRaises(KeyError):other.receive(k)
        self.assertEqual(r.receive(k,2),('unknown',None))
        with self.assertRaises(KeyError):r.submit(('task','absent'),int,1)
    def test_task(self):
        k=self.r.submit(self.names,int,1)
        self.r.update(task='b')
        self.assertEqual(self.r.receive(k,2),('stale',None))
if __name__=='__main__':main()
