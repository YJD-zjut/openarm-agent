from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from .inspection import bind,offer


class TestInspection(TestCase):
    def setUp(self):
        self.source=('s','d415',0)
        self.s=NS(ops=[],locked=False,snap='s',d=NS(time=1.,qpos=np.r_[np.zeros(16),.044],
               qvel=np.zeros(18),ctrl=np.r_[np.zeros(15),.044]),
               planner=NS(allowed=None,payload=None),m=NS(actuator_ctrlrange=np.tile([.012,.044],(16,1))),
               views={'d415':[{}]},plans={'p':('s',np.ones(7),np.zeros(7),np.zeros(3))},
               previews={'p':self.source},view_plans={},current=lambda x:None)
        self.output=dict(executed=False,options=[dict(preview_id='p',extra_inspection_move=False,
                                                    projected_border_px=-16.94,yaw_deg=0)])
        self.value=(dict(fk_px=[23.62],rise=.055),np.ones(7)*.95,[])

    def test_omission_only(self):
        class Body:
            def preview(self,*args,**kwargs):return kwargs
        class Base:
            sim_class=Body
        s=bind(Base).sim_class()
        with patch('rua_r08f.inspection.offer',return_value=self.output) as optional:
            for flag in (False,True):
                self.assertEqual(s.preview(*self.source,fit_wrist=flag),dict(fit_wrist=flag))
            self.assertEqual(s.preview(*self.source),self.output)
            optional.assert_called_once()

    def test_no_plan_for_unneeded_or_occupied_or_changed_state(self):
        with patch('rua_r08f.inspection.option',return_value=self.value) as candidate:
            for px in [None,0.,.01,4.,22.]:
                v=deepcopy(self.output)
                v['options'][0]['projected_border_px']=px
                self.assertIs(offer(self.s,v,self.source),v)
            self.s.planner.payload=object()
            self.assertIs(offer(self.s,self.output,self.source),self.output)
            candidate.assert_not_called()
            self.s.planner.payload=None
            def changed(*a):
                self.s.d.time+=.001
                return self.value
            candidate.side_effect=changed
            with self.assertRaises(RuntimeError):offer(self.s,self.output,self.source)
            self.assertEqual(list(self.s.plans),['p'])
            self.assertFalse(self.s.view_plans)

    def test_route_reference_and_immutable_original(self):
        s=self.s
        route=np.array([np.zeros(7),.5*np.ones(7),np.ones(7)])
        s.plans['p']+= (route,)
        s.candidates=[dict(snapshot_id='s',entry_search=dict(preview_id='p',path=route.tolist()))]
        original=deepcopy(self.output)
        with patch('rua_r08f.inspection.option',return_value=self.value):
            result=offer(s,self.output,self.source)
        a,b=result['options']
        self.assertEqual(a,original['options'][0])
        self.assertEqual(self.output,original)
        key=b['preview_id']
        self.assertNotEqual(key,'p')
        self.assertEqual(s.candidates[0]['entry_search']['inspection_preview_id'],key)
        self.assertEqual(s.previews[key],s.previews['p'])
        self.assertNotIn('p',s.view_plans)
        np.testing.assert_array_equal(s.plans[key][4],route)
        self.assertIsNot(s.plans[key][4],route)
        self.assertEqual(b['inspection_for'],'p')

    def test_tools_and_control(self):
        from .desktop import local_actor
        def build(geometry):
            a=local_actor('samples','event_window',geometry,'framed_pair',workspace='coder')
            setup=a.setup()
            m=deepcopy(a.methods)
            api,=[t['function'] for t in m if t['function']['name']=='prepare_grasp_preview']
            api['parameters']['properties']['fit_wrist'].pop('description')
            return setup,m,a.writes,a.system,a.sim_class.dispatch
        old=build('clearance')
        new=build('inspection')
        self.assertEqual(old,new)
