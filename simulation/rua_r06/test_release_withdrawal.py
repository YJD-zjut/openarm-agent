import unittest
from rua_r06.release_withdrawal import measure


class MeasuredAnchor(unittest.TestCase):
    def events(self,status='segment_finished'):
        return [dict(kind='dispatch',execution='open',cmd=dict(grip=-1)),
                dict(kind='boundary',execution='open',proof=dict(status=status))]
    def row(self,t,z,terminal,key='open'):
        return dict(time=t,tcp=[0,0,z],terminal=terminal,key=[key,'revision'])
    def test_actual_release_end_instead_of_earlier_no_finger_window(self):
        rows=[self.row(1,.001,False),self.row(2,.003,True),self.row(3,.103,True,'move')]
        out=measure(self.events(),rows)['releases'][0]
        self.assertEqual(out['release_end_s'],2)
        self.assertAlmostEqual(out['distance_m'],.1)
    def test_missing_duplicate_and_nonterminal_are_not_anchors(self):
        cases=[[self.row(1,0,False)],
               [self.row(1,0,True),self.row(2,0,True)],
               [self.row(1,0,False),self.row(2,1,True,'move')]]
        for rows in cases:
            with self.subTest(rows=rows),self.assertRaises(ValueError):measure(self.events(),rows)
    def test_unconfirmed_boundary_is_not_promoted(self):
        out=measure(self.events('unknown'),[self.row(1,0,True)])['releases'][0]
        self.assertIsNone(out['measured_displacement'])
        self.assertNotIn('distance_m',out)
    def test_window_excludes_earlier_open_without_inventing_anchor(self):
        self.assertEqual(measure(self.events(),[self.row(1,0,True,'other')])['releases'],[])
    def test_unordered_and_invalid_coordinates(self):
        for rows in ([self.row(2,0,True),self.row(1,0,True,'move')],
                     [self.row(1,float('nan'),True)]):
            with self.assertRaises(ValueError):measure(self.events(),rows)

    def test_retreat_and_return_are_not_mistaken_for_no_retreat(self):
        rows=[self.row(1,0,True),self.row(2,.12,True,'move'),self.row(3,.002,True,'return')]
        out=measure(self.events(),rows)['releases'][0]
        self.assertAlmostEqual(out['distance_m'],.002)
        self.assertAlmostEqual(out['maximum_sampled_displacement']['distance_m'],.12)
        self.assertEqual(out['maximum_sampled_displacement']['key'][0],'move')
