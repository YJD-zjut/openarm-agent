"""Archived hold boundary control, no model or actuator."""
import json
import unittest
from r04_result import rows, root, events
from r04_timing import timing
from r03g_ledger import audit


class Handoff(unittest.TestCase):
    def test_matching_prefix(self):
        def trace(n):
            tag=f'R04S{n}'
            audit(tag,False)
            return (root/tag/'evaluation/trace.jsonl').read_bytes().splitlines()
        fixed=trace(64)
        self.assertEqual(trace(63), fixed[:89])
        self.assertEqual(trace(31)[:90],fixed)
        self.assertEqual(trace(65)[:90],fixed)
        for n in (64,65):
            records=rows(root/f'R04S{n}'/'clock.jsonl')
            self.assertTrue(any(e['kind']=='defer_yield' and e['step']==89 for e in records))
            self.assertEqual([r['step'] for r in records if r['kind']=='yield_hold'],[90])
        receipt=rows(root/'R04S63'/'control/audit.jsonl')[-1]
        self.assertEqual(receipt['error'],'hold_endpoint_residual')
        self.assertTrue(events('R04S63')[-1]['locked'])
        self.assertFalse(any(r['kind']=='consume_review' for r in events('R04S63')))

    def test_actual_decisions(self):
        for tag in ('R04S61','R04S62','R04S65'):
            r=timing(tag)
            self.assertEqual((r['online_samples'],r['tail_steps']),(14,12))
            self.assertEqual(r['revision'],'changed' if tag=='R04S61' else 'stable')
            self.assertEqual(r['opposed_air'],[True,True])
            self.assertEqual(r['dx_mm']>0,tag=='R04S61')
