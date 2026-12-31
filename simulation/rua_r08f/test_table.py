from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from .table_reference import IndependentPlane


class Previous:
    def dispatch(self,tool,**args):
        if args.get('bad'):
            return {'status':'rejected'}
        return self.move(None,None,args.get('gripper_command','close'))

    def move(self,q,f,label):
        if label in ('release','open','close'):
            self.lower_tcp_above_table=None
        self.stages=[dict(plane_reference=dict(applied=False,
            observed_height_m=getattr(self,'grasp_height',None),estimated_offset_m=self.h))]
        return label


class Component(IndependentPlane,Previous):
    d=NS(time=3.2)
    h=.066


class Desk(TestCase):
    def test_stale_and_legacy(self):
        s=Component()
        s.grasp_height=.08
        s.lower_tcp_above_table=.07
        kw=dict(gripper_command='close',action='gripper')
        s.dispatch('execute_robot_action',bad=True,**kw)
        self.assertEqual(s.grasp_height,.08)
        self.assertEqual(s.lower_tcp_above_table,.07)
        s.dispatch('execute_grasp_attempt')
        self.assertEqual(s.grasp_height,.08)
        self.assertIsNone(s.lower_tcp_above_table)
        self.assertFalse(s._individual)

    @patch('rua_r08f.table_reference.fk',return_value=np.diag([1.,-1.,-1.,1.]))
    def test_fresh_without_scope_leakage(self,_):
        s=Component()
        for h in (.066,.042):
            s.grasp_height=.097
            s.h=h
            with patch('rua_r08f.table_reference.offset',return_value=h):
                s.dispatch('execute_robot_action',action='gripper',gripper_command='close')
            self.assertEqual(s.grasp_height,max(.05,h))
            self.assertEqual(s.lower_tcp_above_table,h)
            self.assertTrue(s.stages[0]['plane_reference']['applied'])
            s.dispatch('execute_robot_action',action='gripper',gripper_command='release')
            self.assertNotIn('grasp_height',vars(s))
            self.assertIsNone(s.lower_tcp_above_table)
            self.assertIsNone(s._desk_reference)

    @patch('rua_r08f.table_reference.fk',return_value=np.eye(4))
    @patch('rua_r08f.table_reference.offset',return_value=.066)
    def test_tilt_is_not_a_table_hypothesis(self,*_):
        s=Component()
        s.dispatch('execute_robot_action',action='gripper',gripper_command='close')
        self.assertIsNone(s.lower_tcp_above_table)
        self.assertIsNone(s._desk_reference)


class TableBinding(TestCase):
    def test_bound_equivalence_at_public_entry(self):
        from .desktop import local_actor
        before=local_actor('samples','archive','bound')
        after=local_actor('samples','archive','desk')
        self.assertEqual(after.setup(),before.setup())
        self.assertEqual(after.system,before.system)
        self.assertEqual(after.writes,before.writes)
        self.assertEqual(after.sim_class.__bases__,(IndependentPlane,before.sim_class))
        self.assertNotIn('ContactClock',[c.__name__ for c in after.sim_class.__mro__])
        self.assertFalse(issubclass(before.sim_class,IndependentPlane))
