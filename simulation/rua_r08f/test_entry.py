"""Read-only proposal invariants and dispatch through the standard move."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from .entry import Routed,rotations


class Search:
    def prepare_grasp_preview(self,*args,**kw):
        if self.miss=='direct':
            return dict(options=[dict(preview_id='direct')])
        if self.miss=='changed':
            self.d.time+=.1
        self.candidates.append(dict(snapshot_id=self.snap,rejected='collision',yaw_deg=0))
        if self._blocked is not None:
            u=self.path[-1]
            self._blocked.append((0,u,u,u/2,None))
        raise ValueError('not open' if self.miss=='open' else 'candidate_search_exhausted')

    def current(self,sid):
        if self.miss=='stale':
            raise ValueError('stale_snapshot')

    def move(self,q,f,label):
        self.moves.append((q.tolist(),f,label))
        if self.miss=='stop':
            raise ValueError('visual_target_changed')


class Example(Routed,Search):
    def __init__(self):
        self.ops=[]
        self.snap='id'
        self.active=None
        self.locked=False
        self.m=NS(jnt_range=np.tile([-2.,2.],(18,1)),actuator_ctrlrange=np.tile([.012,.044],(16,1)))
        self.d=NS(qpos=np.r_[np.zeros(16),.044],qvel=np.zeros(18),ctrl=np.r_[np.zeros(15),.044],time=0.)
        self.path=np.array([np.full(7,i/3) for i in range(4)])
        self.planner=NS(allowed=None,payload=None,check=lambda d,path:[])
        self.miss='entry'
        self.candidates=[]
        self.plans={}
        self.view_plans={}
        self.moves=[]

    def propose(self,**kw):
        return self.prepare_grasp_preview(item={'span':[.048,.048]},alternatives=True,**kw)


class Contract(TestCase):
    def test_retain_rejection_and_single_use_checked_path(self):
        s=Example()
        with patch('rua_r08f.entry.connect',return_value=dict(status='ompl_exact',path=s.path.tolist())):
            opt,=s.propose()['options']
        self.assertEqual(opt['approach_segments'],3)
        self.assertTrue(s.candidates[0]['rejected'])
        sid,u,q,c,path=s.plans.pop(opt['preview_id'])
        self.assertEqual(sid,'id')
        self.assertFalse(s.moves or s.ops)
        s.active=('owner',None)
        s.ops=[{}]
        s.enter_waypoints(path,u)
        self.assertEqual(s.moves,[(v.tolist(),.044,'approach') for v in path[1:-1]])

    def test_no_retry_on_direct_lock_refusal_budget_or_local_collision(self):
        with patch('rua_r08f.entry.connect') as planner:
            for reason in ('open','stale','changed','locked','allowed','payload','budget','local','not_open'):
                s=Example()
                s.miss=reason
                if reason=='locked':s.locked=True
                if reason in ('allowed','payload'):setattr(s.planner,reason,0)
                if reason=='local':s.planner.check=lambda d,p:['collision']
                if reason=='not_open':s.d.ctrl[15]=.025
                with self.assertRaises(ValueError):
                    s.propose(**({'budget':3} if reason=='budget' else {}))
                self.assertFalse(s.moves or s.ops or s.plans)
                self.assertIsNone(s._blocked)
            s=Example()
            s.miss='direct'
            self.assertEqual(s.propose()['options'][0]['preview_id'],'direct')
            planner.assert_not_called()

    def test_recheck_and_interrupt(self):
        for reason in ('stale','bad_goal','limit','invalid','collision','not_bound','short','loaded','stop'):
            s=Example()
            s.miss=reason
            s.ops=[{}]
            if reason!='not_bound':s.active=('owner',None)
            path=s.path.copy()
            if reason=='stale':s.d.qpos[9]+=.01
            if reason=='bad_goal':path[-1,0]+=1e-9
            if reason=='limit':path[1,0]=3.
            if reason=='invalid':path[1,0]=np.nan
            if reason=='collision':s.planner.check=lambda d,p:['collision']
            if reason=='short':path=path[[0,-1]]
            if reason=='loaded':s.planner.payload='loaded'
            with self.assertRaises(ValueError):
                s.enter_waypoints(path,s.path[-1])
            self.assertEqual(len(s.moves),int(reason=='stop'))

    def test_width_projection(self):
        self.assertEqual(len(list(rotations(dict(span=[.048,.048])))),56)
        for a,b in ((.048,.076),(.048,.048),(.020,.090)):
            for v in rotations(dict(span=[a,b])):
                w=a*abs(np.sin(np.deg2rad(v)))+b*abs(np.cos(np.deg2rad(v)))
                self.assertTrue(.036<=w<=.078)


class Framing(TestCase):
    def test_explicit_setting_wins_and_omission_only_extends_new_angles(self):
        from .entry import Framed
        class Spy:
            def preview(self,*args,fit_wrist):
                return fit_wrist,self.supplemental(None,None)
        class Subject(Framed,Spy):
            cfg={}
        s=Subject()
        old=s.cfg
        with patch.object(Routed,'supplemental',lambda self,*a:self.cfg.get('predict09',False)):
            self.assertEqual(s.preview('s','d415',1),(False,True))
            self.assertEqual(s.preview('s','d415',1,fit_wrist=False),(False,False))
            self.assertEqual(s.preview('s','d415',1,fit_wrist=True),(True,False))
            self.assertIs(s.cfg,old)
            self.assertFalse(s.survey)

    def test_same_abilities_and_task(self):
        from .desktop import local_actor
        import copy
        for ws in ('duplex','coder'):
            cfg=[]
            for fixture in ('ordinary','flex_pair'):
                a=local_actor('samples','receipts','seeded',fixture,workspace=ws)
                scene,tools,task,limit=a.setup()
                methods=copy.deepcopy(getattr(a,'methods',tools))
                preview,=[x['function'] for x in methods if x['function']['name']=='prepare_grasp_preview']
                p=preview['parameters']['properties']['fit_wrist']
                self.assertEqual(p.pop('type'),'boolean')
                p.pop('description')
                cfg.append((a.writes,scene,methods,task,limit))
            self.assertEqual(*cfg)
