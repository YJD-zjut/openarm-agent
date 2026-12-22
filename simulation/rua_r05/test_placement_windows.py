import unittest
from copy import deepcopy
from rua_r05.placement_windows import placement, SIDE
from r04b_tasks_score import motion


class Placement(unittest.TestCase):
    def test_blue_held_only_then_released(self):
        a,b=(next(g for g in SIDE if SIDE[g]==s) for s in (0,1))
        def step(t,y,h):
            return dict(time=t,terminal=True,tcp=[0,y,h+.1],
                objects={'19':dict(links=[1],xyz=[0,0,0],clearance=0),
                         '21':dict(links=[] if h else [1],xyz=[0,y,h],clearance=h)},
                fingers=[[a,21,True],[b,21,True]] if h else [])
        rows=[step(0,0,0),step(1,0,.04),step(2,.06,.04)]
        self.assertIsNone(placement(rows,21)['table_no_finger_s'])
        rows.extend([step(3,.06,0),step(4,.06,0)])
        rows[-1]['tcp'][2]+=.1
        old=deepcopy(rows)
        result=placement(rows,21)
        self.assertEqual(result['dy_since_high_m'],.06)
        self.assertEqual(result['table_no_finger_s'],1)
        self.assertEqual(result['max_free_clearance_m'],.04)
        self.assertAlmostEqual(result['tcp_withdrawal_m'],.1)
        self.assertEqual(rows,old)
        first=placement(rows,19)
        self.assertIsNone(first['first_high_time_s'])
        self.assertTrue(motion(rows).items()<=first.items())
        with self.assertRaises(ValueError):placement(rows,22)
        rows[0]['terminal']=False
        with self.assertRaises(ValueError):placement(rows,19)

    def test_retention_observes_gaps_and_two_references(self):
        from rua_r05.placement_windows import retention
        contacts=[[next(g for g in SIDE if SIDE[g]==i),21,True] for i in (0,1)]
        def row(t,z,links):
            return dict(time=t,objects={'21':dict(xyz=[0,0,z],clearance=z,links=links)},
                        fingers=contacts)
        sequence=[row(0,.02,[1]),row(1,.04,[])]
        self.assertIsNone(retention(sequence,21,0)['first_above_both_s'])
        sequence.extend([row(2,.07,[]),row(3,.07,[23]),row(4,.08,[])])
        result=retention(sequence,21,0)
        self.assertTrue(result['end_opposed_free'])
        self.assertEqual(result['first_above_both_s'],2)
        self.assertEqual(result['lost_samples_after_first'],1)
        self.assertEqual(result['observed_after_first_s'],2)
        self.assertIsNone(retention(sequence,21,.06)['first_above_both_s'])

    def test_unknown_after_last_body_and_shared_timestamp(self):
        from rua_r05.placement_windows import partition
        def d(k):return dict(kind='dispatch',execution=k)
        def s(k,t,terminal=True):return dict(key=[k,'v'],time=t,terminal=terminal)
        rows=[s('init',0),s('first',1),s('unknown',1,False),s('unknown',2)]
        before=[d('first'),d('unknown')]
        a,b=partition(rows,before,[])
        self.assertEqual(a,rows)
        self.assertEqual(b,[rows[-1]])
        a,b=partition(rows+[s('new',2,False),s('new',3)],before,[d('new')])
        self.assertEqual(a,rows)
        self.assertEqual(len(b),3)
        for bad in (rows[:-1],rows+[s('stray',3)],rows+[s('first',3)]):
            with self.assertRaises(ValueError):partition(bad,before,[])
        with self.assertRaises(ValueError):partition(rows,before,[d('unknown')])
