from types import SimpleNamespace as NS
from copy import deepcopy
import unittest
from unittest.mock import patch
from .desktop import local_actor
from .relative import annotate,Relative
from rua_r08m.foundation.controls import check_sensor


class Base:
    def call(self,*args):return self.orig


class Trial(Relative,Base):
    pass


class TestRelative(unittest.TestCase):
    def test_unranked(self):
        g={'current_tcp':[.32,-.125,.45]}
        points=[[.22,-.11,22],[.21,-.18,50]]
        original={'body_only_samples':{'base_xy_m_and_nearest_edge_mm':points}}
        x=deepcopy(original)
        value=annotate(original,g)
        self.assertEqual(original,x)
        self.assertEqual(value['coordinate_index']['rows'],[[.22,-.11,-100.,15.],[.21,-.18,-110.,-55.]])
        check_sensor(value)
        with self.assertRaises(ValueError):annotate(original,dict(current_tcp=[0,0,float('nan')]))

    @patch('rua_r08f.relative.geometry')
    def test_no_stale_or_dispatch(self,geom):
        s=NS(snap='view',locked=False,ops=[1])
        obj=Trial()
        row=dict(snapshot_id='view',operation_number=1,executed=False,route_found=False)
        q=dict(snapshot_id='view')
        call=lambda:obj.call(s,'plan_tcp_route',q,{})
        for update in (dict(halted=True),dict(error='rejected'),dict(partial=True),dict(execution_unknown=True),
                       dict(snapshot_id='other'),dict(operation_number=0),dict(executed=True),dict(route_found=True)):
            obj.orig=dict(row,**update)
            self.assertIs(call(),obj.orig)
        obj.orig=row
        s.locked=True
        self.assertIs(call(),obj.orig)
        geom.assert_not_called()
        s.locked=False
        geom.return_value={}
        self.assertIs(call(),row)
        geom.assert_called_once()

    def test_permissions(self):
        a,b=[local_actor('visual','journal',k,'delivery-pulse') for k in ('seeded','relative')]
        self.assertEqual(a.setup(),b.setup())
        self.assertEqual((a.writes,a.system),(b.writes,b.system))
        for key in ('move','dispatch','segment_progress','prepare_grasp_preview'):
            self.assertIs(getattr(a.sim_class,key),getattr(b.sim_class,key))

    def test_delta(self):
        v=dict(goal_tcp_base_m=[[1,0,0,.3],[0,1,0,0],[0,0,1,1.4],[0,0,0,1]],
               nominal_base_translation_m=[0,0,.9])
        g=dict(current_tcp=[.3,0,.5],wrist_axis_point_in_tcp=[0,0,0],
               shoulder_axis_point=[0,0,.3],shoulder_to_wrist_upper_bound=.6)
        a=annotate(v,g,route=True)['endpoint_context']
        self.assertTrue(a['outside_including_solver_tolerance'])
        self.assertEqual(a['absolute_goal_base_m'],[.3,0,1.4])
        with self.assertRaises(ValueError):annotate(v,dict(g,current_tcp=[0,0,.5]),route=True)
