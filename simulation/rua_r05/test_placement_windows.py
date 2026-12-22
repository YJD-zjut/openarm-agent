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
