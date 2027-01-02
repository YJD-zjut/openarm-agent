"""Opt-in alignment timing and observed closing region. No world writer."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock,patch
import numpy as np

from .alignment_path import default_body,path,swept_alignment
from .alignment_response import current
from .finger_sweep import annotate
from .desktop import local_actor


class Alignment(TestCase):
    def setUp(self):
        m=default_body()
        self.a=a=m.actuator_ctrlrange[8:].mean(axis=1)
        a[-1]=m.actuator_ctrlrange[15,1]
        self.b=b=a.copy()
        b[1]+=.1
        p=NS(allowed=None,payload=None,check=Mock(return_value=[]))
        self.s=NS(locked=False,m=m,planner=p,d=NS(ctrl=np.r_[np.zeros(8),a],qpos=np.zeros(18)))

    def test_does_not_change_goal_or_slide(self):
        s=self.s
        cmd,row=swept_alignment(s,self.a,self.b,650,'matched')
        np.testing.assert_array_equal(cmd[-1],self.b)
        np.testing.assert_array_equal(cmd[:,7],np.full(len(cmd),.044))
        d,q=s.planner.check.call_args.args
        self.assertIs(d,s.d)
        np.testing.assert_array_equal(q[0],d.qpos[9:16])
        np.testing.assert_array_equal(q[1],self.a[:7])
        np.testing.assert_array_equal(q[2:],cmd[:,:7])
        self.assertEqual(row['additional_sweep_nodes'],len(cmd)+2)
        self.assertEqual(row['reference_ms'],len(cmd))

    def test_guard_and_authority(self):
        self.s.planner.check.return_value=['veto']
        with self.assertRaisesRegex(ValueError,'collision'):
            swept_alignment(self.s,self.a,self.b,650,'matched')
        self.s.planner.check.reset_mock()
        for key,value in [('allowed','block0'),('payload',('not','empty'))]:
            with patch.object(self.s.planner,key,value),self.assertRaisesRegex(ValueError,'state'):
                swept_alignment(self.s,self.a,self.b,650,'matched')
        bad=self.b.copy()
        bad[-1]=.012
        with self.assertRaisesRegex(ValueError,'state'):
            swept_alignment(self.s,self.a,bad,650,'matched')
        self.s.planner.check.assert_not_called()
        with self.assertRaises(ValueError):
            path(self.a[:7],np.full(7,np.nan),650)

    def test_original_exact_no_op_and_no_stale_images(self):
        with patch('rua_r08f.alignment_response.current',return_value=dict(mode='original')):
            c,r=swept_alignment(self.s,self.a,self.b,650,'observed')
            self.assertIsNone(c)
            self.assertEqual(r['source'],'original')
            self.s.planner.check.assert_not_called()
        self.s.snap='new'
        self.s.ops=[dict(alignment=dict(snapshot_id='old'),status='started',tool='execute_grasp_attempt')]
        with self.assertRaisesRegex(ValueError,'identity'):
            current(self.s,self.a,self.b,650)

    def test_opt_in_only(self):
        def build(k):
            a=local_actor('samples','linked_window','observed',k,workspace='coder')
            return a.sim_class
        self.assertFalse(hasattr(build('preferred_long'),'alignment_profile'))
        self.assertIs(build('aware_long').move,build('preferred_long').move)
        self.assertEqual(build('aware_long').alignment_profile,'observed')
        self.assertEqual(build('aware_short').alignment_profile,'observed')
        self.assertEqual(build('aware_record').alignment_profile,'observed')


class FingerSweep(TestCase):
    def fake(self):
        rows=[dict(preview_id=k,yaw_deg=i) for i,k in enumerate(('a','b','c'))]
        opts=dict(options=rows,executed=False)
        m=default_body()
        p=NS(payload=None,allowed=None)
        s=NS(m=m,d=NS(qpos=np.r_[np.zeros(16),.044,.044],qvel=np.zeros(18),
                    ctrl=np.r_[np.zeros(15),.044],time=1.),planner=p,locked=False,ops=[],snap='s',
             plans={x:('s',None,np.full(7,float(i))) for i,x in enumerate('abc')},
             current=Mock(),previews={k:('s','d415',0) for k in 'abc'},
             frames={'d415':(None,None,np.eye(4))},views={'d415':[dict(edge=False)]*2})
        return s,opts

    def test_only_annotations_no_candidate_removed_or_reordered(self):
        s,v=self.fake()
        good=dict(status='target_only_in_sweep',neighbor_index=None,first_neighbor_slider_mm=None)
        bad=dict(status='neighbor_before_or_with_target',neighbor_index=1,first_neighbor_slider_mm=35.)
        with patch('rua_r08f.finger_sweep.excluded',return_value=False), \
             patch('rua_r08f.finger_sweep.predict',return_value=[bad,good,good]):
            out=annotate(s,v,'s','d415',0)
            self.assertEqual([r['preview_id']for r in out['options']],list('abc'))
            self.assertEqual(out['options'][0]['closing_sweep']['other_d415_index'],1)
            self.assertTrue(all('closing_sweep' not in r for r in v['options']))
            s.previews['b']=('s','d415',1)
            with self.assertRaisesRegex(RuntimeError,'unbound'):
                annotate(s,v,'s','d415',0)

    def test_projection_not_available_is_not_clearance(self):
        s,v=self.fake()
        with patch('rua_r08f.finger_sweep.excluded',return_value=False), \
             patch('rua_r08f.finger_sweep.predict',side_effect=ValueError('edge')):
            self.assertIs(annotate(s,v,'s','d415',0),v)
        self.assertIs(annotate(s,v,'s','d435',0),v)
