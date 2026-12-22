import tempfile
from pathlib import Path
import unittest
from rua_r05.assets import Assets

class Persistence(unittest.TestCase):
    def test_recovery_preserves_history_without_execution(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'assets.jsonl'
            a=Assets(p)
            a.put('decision',{'tool':'move'}, {'verification':'unverified'})
            a.put('decision',{'tool':'observe'}, {'verification':'unverified'})
            b=Assets(p)
            self.assertEqual(b.read()['keys'],{'decision':2})
            self.assertEqual(b.read('decision')['current']['value'],{'tool':'observe'})
            self.assertEqual(b.read('decision')['revisions'],[1,2])
            self.assertEqual(b.read('decision')['current']['provenance']['verification'],'unverified')
    def test_invalid_data_does_not_append(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal'
            a=Assets(p)
            with self.assertRaises(ValueError):a.put('x',float('nan'),{})
            self.assertFalse(p.exists())
            with self.assertRaises(ValueError):a.read('missing')
    def test_corrupt_tail_is_not_silently_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal';p.write_text('{"revision":4}\n')
            with self.assertRaises(ValueError):Assets(p)

    def test_read_and_save_do_not_access_body_or_resolve_unknown(self):
        from types import SimpleNamespace
        from rua_r05.workspace import Session
        with tempfile.TemporaryDirectory() as d:
            s=object.__new__(Session)
            s.diagnostic=False
            s.seen=set()
            s.arm=SimpleNamespace(run=Path(d))
            s.snapshot=None
            s.source='autonomous'
            s.unknown=True
            events=[]
            s.event=lambda name,**data:events.append((name,data))
            r=s.actor('a','save_asset',dict(key='plan',value={'guess':'blue'}))
            self.assertEqual(r['status'],'read')
            self.assertTrue(s.unknown)
            self.assertEqual(s.actor('b','read_asset',dict(key='plan'))['asset']['current']['value'],{'guess':'blue'})
            self.assertTrue(s.unknown)
            with self.assertRaises(ValueError):s.actor('b','read_asset',{})
            self.assertEqual([n for n,_ in events],['asset_request','asset_result','asset_request','asset_result'])

    def test_two_holders_refresh_revision_and_reads(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal'
            a,b=Assets(p),Assets(p)
            a.put('x',1,{})
            b.put('x',2,{})
            a.put('x',3,{})
            self.assertEqual(b.read('x')['revisions'],[1,2,3])
            self.assertEqual(Assets(p).read('x')['current']['value'],3)

    def test_partial_tail_remains_corrupt_and_not_appended(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal';a=Assets(p)
            p.write_text('{"revision":1}')
            before=p.read_bytes()
            with self.assertRaises(ValueError):a.put('x',2,{})
            self.assertEqual(p.read_bytes(),before)

    def test_two_processes_share_append_transaction(self):
        import multiprocessing as mp
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal'
            def write(label):
                a=Assets(p)
                for i in range(10):a.put(label,i,{})
            ctx=mp.get_context('fork')
            jobs=[ctx.Process(target=write,args=(s,)) for s in ('a','b')]
            for j in jobs:j.start()
            for j in jobs:
                j.join(10)
                self.assertEqual(j.exitcode,0)
            a=Assets(p)
            self.assertEqual(len(a.records),20)
            self.assertEqual({r['revision']for r in a.records},set(range(1,21)))
