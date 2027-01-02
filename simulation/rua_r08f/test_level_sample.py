from unittest import TestCase
from unittest.mock import patch
import numpy as np
from model import half
from .area import sample_points
from .level_sample import propose,usable
from .observed_sweep import level_preview
from .support_map import PIXEL,cell,describe


class TestLevelSample(TestCase):
    def setUp(self):
        self.h=np.zeros(tuple(np.rint(2*half[1::-1]/PIXEL).astype(int)))
        self.span=[.03,.04]

    def test_all_rows_visible_no_random_side_effect(self):
        h=self.h
        h[::50,::50]=.01
        h[-30:]=-np.inf
        h[50:70,40:90]=np.nan
        rng=np.random.get_state()
        a=propose(h,self.span)
        np.testing.assert_array_equal(a,propose(h,self.span))
        state=np.random.get_state()
        for x,y in zip(rng,state,strict=True):np.testing.assert_array_equal(x,y)
        self.assertEqual(len(set(map(tuple,a))),len(sample_points()))
        d=describe(h,[[*xy,0] for xy in a],self.span)
        self.assertTrue(all(r[4:]==[d['window_cells'],0,0] for r in d['rows']))

    def test_one_remaining_center_and_its_loss(self):
        h=self.h
        h[:]=-np.inf
        self.assertEqual(propose(h,self.span).shape,(0,2))
        h[10:27,25:42]=0.
        self.assertEqual(usable(h,self.span).sum(),1)
        p,=propose(h,self.span)
        np.testing.assert_array_equal(cell(p),[33,18])
        for z in (np.nan,-np.inf,.004):
            h[10,25]=z
            self.assertEqual(usable(h,self.span).sum(),0)
        h[:]=0.
        v=usable(h,self.span)
        self.assertFalse(v[:9].any() or v[:,:9].any() or v[-9:].any() or v[:,-9:].any())
        with self.assertRaises(ValueError):propose(h,[0,.1])

    def test_sparse_misses_preserve_original_and_traces(self):
        for sample in ([],[[.1,.2,50,90,100,0,0,'ik']]):
            log=[]
            def fake(*a,details,proposal=None):
                details.append('new' if proposal else 'old')
                return dict(rows=sample) if proposal else dict(source='old')
            with patch('rua_r08f.observed_sweep.preview',side_effect=fake):
                self.assertEqual(level_preview(details=log),dict(source='old'))
            self.assertEqual(log,['old'])

    def test_preserve_every_point_and_status(self):
        rows=[[.11,.19,50,90,100,0,0,'nominal'],[.12,.18,51,95,100,0,0,'ik']]
        with patch('rua_r08f.observed_sweep.preview',return_value=dict(window_cells=100,rows=rows)):
            v=level_preview()
            self.assertEqual([r[:4]+v['each_window_level_raised_unknown']+r[4:] for r in v['rows']],rows)
            rows[0][4:7]=[99,0,1]
            with self.assertRaises(ValueError):level_preview()
