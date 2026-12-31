import unittest
from .ledger import owners


class LedgerBoundary(unittest.TestCase):
    def test_no_early_commit_or_cross_turn_seal(self):
        a=[dict(kind='preflight',turn=1),dict(kind='stream_end',turn=1,completed_ns=2),
           dict(kind='charge',turn=1)]
        b=[dict(kind='runtime_call',stage='committed',run='x',cid='c',host_ns=4,origin='native',tool='move'),
           dict(kind='runtime_call',stage='returned',run='x',cid='c',host_ns=5,receipt='read')]
        self.assertEqual(owners(a+b,'x')['invocations'],1)
        for malformed in (a+a[:1]+b,a[:-1]+b,a+b+b,a+[a[-1]],a+b[:-1],
                          [a[0],dict(a[1],turn=2),a[2]],a+[b[0],dict(b[1],host_ns=3)]):
            with self.assertRaises(ValueError):owners(malformed,'x')
