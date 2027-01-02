"""No physical service. Test binding, ambiguity, camera frame and gaps."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from model import axes,table,half
from .surface_span import ends,exclusive,compare,visible
from .task_window import summary


def ops():
    def op(n,*steps,success=True):
        return dict(operation_number=n,attempt_id=str(n),halted=False,partial=not success,
                    feedback_end=dict(evidence_id=str(n)),stages=list(steps),
                    status='completed' if success else 'stopped')
    return dict(a=op(1,'close','lift'),b=op(2,'carry',success=False),
                c=op(3,'carry','lower','release','withdraw'))


def view(col,t,*,hole=False):
    z=np.full((480,640),.8)
    rgb=np.full(z.shape+(3,),30,np.uint8)
    if hole:z[210:270,225:300]=0
    z[220:260,col:col+40]=.75
    rgb[220:260,col:col+40]=[40,30,180]
    pose=np.eye(4)
    pose[:3,:3]=axes@np.diag([1.,-1.,-1.])
    pose[:3,3]=table+axes[:,2]*(half[2]+.8)
    return (rgb,z,pose),dict(sim_s=float(t),operation=t,evidence_id=str(t))


class TestSpan(TestCase):
    def test_only_bound_returns(self):
        data=ops()
        self.assertEqual([k for k,_ in ends(data,'c')],['a','c'])
        for k,over in [('a',dict(partial=True)),('b',dict(execution_unknown=True)),
                       ('b',dict(stages=['release'])),('b',dict(halted=True)),
                       ('c',dict(feedback_end=None)),('c',dict(status='stopped'))]:
            other=deepcopy(data)
            other[k].update(over)
            self.assertIsNone(ends(other,'c'))
        self.assertIsNone(ends(dict(data,duplicate=data['a']),'c'))
        del data['b']
        self.assertIsNone(ends(data,'c'))

    def test_cannot_join_unbound_evidence(self):
        item=ops()['a']
        with patch('rua_r08f.surface_span.pixels',return_value=(None,dict(call_id='other'))):
            with self.assertRaisesRegex(ValueError,'unbound'):visible(None,'a',item)

    def test_no_choice_in_a_tie(self):
        a=dict(edge=False,rgb=[19,20,91],height=.05,span=[.05,.05])
        b=SimpleNamespace(anchor=SimpleNamespace(color_std=np.array([14]*3)))
        patch=(a,b,None)
        self.assertEqual(exclusive([patch],[patch]),{0:0})
        self.assertEqual(exclusive([patch],[patch,patch]),{})
        self.assertEqual(exclusive([patch,patch],[patch]),{})

    def test_same_frame_and_clock(self):
        left,right=view(240,1),view(301,2)
        with self.assertRaises(ValueError):compare(right,left)
        with self.assertRaises(ValueError):compare(left,left)
        right[0][2][0,-1]+=.005
        with self.assertRaises(ValueError):compare(left,right)

    def test_old_top_vacated_and_gap_unseen(self):
        old=view(240,1)
        self.assertIsNone(compare(old,view(240,2),grid=True))
        v=compare(old,view(310,2),grid=True)
        a=v['comparisons'][0]
        self.assertGreater(a['old_footprint']['top_to_table_cells'],0)
        self.assertGreater(a['new_footprint']['table_to_top_cells'],0)
        g=compare(old,view(310,2,hole=True),grid=True)
        old_cells=g['comparisons'][0]['old_footprint']
        self.assertEqual(old_cells['top_to_table_cells'],0)
        self.assertEqual(old_cells['seen_other_time'],0)
