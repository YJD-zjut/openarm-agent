"""No robot or model. Consumer and permission regression; real traces separate."""
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import patch
from pathlib import Path
import unittest
import numpy as np
from .approach import OpenMotion,describe
from .free_osc import body,visible


class Base:
    def __init__(self):
        self.events=[]
        self.arm=NS(run=Path('.'),data={})
        self.unknown=self.readonly=self.diagnostic=False
        self.log=NS(inflight=None)
        self.snapshot=dict(snapshot_id='a')
        self.state=dict(locked=False,status='confirmed',id='t0',contact_checks=dict(empty=True))
        self.plans={'p1':dict(state='t0',snapshot='a',ref='p1',prediction=dict(target={'xyz':[1,2,3]}))}
        self.response=dict(status='read',**self.plans['p1'])
        self.bound=True
    def check_binding(self,rec,x,fresh):return self.bound
    def current(self):return self.state
    def event(self,kind,**data):self.events.append((kind,data))
    def feedback(self,cid,result):return result


class Candidate(OpenMotion,Base):pass


class Sweeps(unittest.TestCase):
    def test_hit_and_miss_are_not_status(self):
        p=dict(converged=True,xyz=np.zeros((26,3)))
        p['xyz'][25,1]=.09
        r=describe(p,[dict(end_index=1,points={'gripper0_finger1_collision':1})])
        self.assertEqual([0,.09,0],r['estimated_tcp_world_m'])
        self.assertEqual(['finger1'],r['parts'])
        self.assertNotIn('status',r)
        p['converged']=False
        q=describe(p,[])
        self.assertNotIn('parts',q)
        self.assertIn('not clearance',q['basis'])
        self.assertFalse(q['reached_in_estimate'])

    def test_bound_only(self):
        s=Candidate()
        self.assertTrue(s.applicable(s.response))
        for k,v in (('unknown',True),('snapshot',None),('readonly',True),
                    ('bound',False),('diagnostic',True),('log',NS(inflight='old'))):
            t=Candidate()
            setattr(t,k,v)
            self.assertFalse(t.applicable(t.response))
        for k,v in (('status','unknown'),('fresh',False),('snapshot','old'),
                    ('state','other'),('prediction',{}),('ref','p2')):
            self.assertFalse(s.applicable(dict(s.response,**{k:v})))
        for k,v in (('status','unknown'),('id','other'),('locked',True),
                    ('contact_checks',dict(empty=False))):
            t=Candidate()
            t.state[k]=v
            self.assertFalse(t.applicable(t.response))

    def test_empty_is_not_open(self):
        s=Candidate()
        for cmd,want in ((dict(grip=1),False),(dict(xyz=[1,2,3]),False),
                         (dict(grip=-1,drive_steps=1),False),(dict(grip=-1),True),
                         (dict(grip=1,drive_steps=7),False)):
            s.event('dispatch',cmd=cmd)
            self.assertEqual(want,s.applicable(s.response))

    def test_read_only(self):
        s=Candidate()
        before=deepcopy(s.response)
        with patch.object(Path,'read_bytes',return_value=b'x'),patch(
                'rua_r08f.approach.forecast',return_value=({'explanation':1},{'hits':[]})) as f:
            out=s.feedback('id',s.response)
            self.assertEqual(before,s.response)
            self.assertEqual(before,{k:v for k,v in out.items() if k!='unloaded_direct_osc'})
            self.assertEqual(f.call_count,1)
            self.assertEqual(s.events[0][0],'osc_estimate')
            s.unknown=True
            self.assertIs(s.feedback('old',s.response),s.response)
            self.assertEqual(f.call_count,1)
        s=Candidate()
        with patch.object(Path,'read_bytes',return_value=b'bad'):
            self.assertEqual(before,s.feedback('bad',s.response))
            self.assertEqual(s.events[-1][0],'osc_estimate_missing')

    def test_input_isolation(self):
        with self.assertRaises(ValueError):body(b'<mujoco/>')
        d={'arm_q':np.zeros(7),'jaw':np.zeros(2),'eef':np.zeros(3),'quat':np.ones(4),
           'measured_qvel':np.r_[np.ones(9),np.nan],'world':123,'contacts':42}
        for c in ('agentview','robot0_eye_in_hand'):
            d.update({c:np.zeros((384,384,3),dtype='uint8'),c+'_z':np.ones((384,384)),
                      c+'_K':np.eye(3),c+'_T':np.eye(4)})
        z=visible(d)
        self.assertNotIn('world',z)
        self.assertNotIn('contacts',z)
        np.testing.assert_array_equal(z['dq'],np.ones(9))
        d['robot0_eye_in_hand_z'][:]=np.nan
        self.assertRaises(ValueError,visible,d)
