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

    def test_component_requires_verified_source_and_binding(self):
        import json
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root=Path(folder)
            outer=dict(id='p',function=dict(name='workspace',arguments='{}'))
            (root/'1.response').write_text(json.dumps(dict(choices=[dict(message=dict(tool_calls=[outer]))])))
            ev=[dict(kind='preflight',turn=1),
                dict(kind='runtime_call',run='x',cid='child',stage='committed',
                     origin='notebook',tool='move',args_sha=sha256(b'{}').hexdigest(),host_ns=4),
                dict(kind='runtime_call',run='x',cid='child',stage='returned',receipt='read',host_ns=5),
                dict(kind='stream_end',turn=1,completed_ns=7),dict(kind='charge',turn=1)]
            rpc=dict(tool='move',turn=1,parent='p',args={},host_ns=3,live={'frame':2})
            self.assertEqual(owners(ev,'x',root,notebook={'child':rpc})['invocations'],1)
            for change in [dict(parent='q'),dict(tool='read'),dict(turn=2),dict(live=None),dict(args={'n':2})]:
                with self.assertRaises(ValueError):
                    owners(ev,'x',root,notebook={'child':dict(rpc,**change)})
            with self.assertRaises(ValueError):owners(ev,'x',root)
