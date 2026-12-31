"""No command, payload, fixture, render, policy or simulator step."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
import numpy as np
from .area import BodyHints, envelope, sample_points, table, half, axes
from .desktop import local_actor


class Base:
    def call(self,*args):
        return self.orig


class Reader(BodyHints,Base):
    def __init__(self,v):
        self.orig=v

    def read(self,key):
        self.s=NS(locked=False,get_robot_state=lambda:dict(joint_state=dict(
            name=list(range(18)),position=list(range(18)))))
        return self.call(self.s,key,{},None)


class Area(unittest.TestCase):
    def test_interface(self):
        l=local_actor('samples','archive','desk')
        r=local_actor('samples','archive','area')
        self.assertEqual(r.setup(),l.setup())
        self.assertEqual(r.system,l.system)
        self.assertEqual(l.writes,r.writes)
        self.assertEqual(l.sim_class.__bases__,r.sim_class.__bases__)
        self.assertNotIn('ContactClock',[c.__name__ for c in r.sim_class.__mro__])

    @patch('rua_r08f.area.envelope')
    def test_actual_miss_only(self,f):
        f.return_value={'test':[]}
        r=Reader(dict(reason='bounded_transport_search_failed',partial=False,halted=False,
                      placement_geometry={'sample':1},current_camera_snapshot_id=None))
        k='place_on_support'
        for key in ('partial','halted','execution_unknown'):
            self.assertIs(Reader(dict(r.orig,**{key:True})).read(k).get('body_only_samples'),None)
        self.assertIs(r.read('get_robot_snapshot'),r.orig)
        v=Reader(dict(executed=False,geometry={'sample':1},nominal_route_found=True))
        self.assertIs(v.read('check_placement'),v.orig)
        f.assert_not_called()
        a=r.read(k)
        f.assert_called_once_with(list(range(9,17)),{'sample':1})
        a['body_only_samples']['test'].append(1)
        self.assertEqual(f.return_value['test'],[])
        self.assertIsNone(a['current_camera_snapshot_id'])
        self.assertEqual(r.orig,{k:v for k,v in a.items() if k!='body_only_samples'})
        f.side_effect=ValueError('bad')
        self.assertEqual(r.read(k)['body_only_samples'],dict(unavailable='ValueError'))
        self.assertNotIn('body_only_samples',r.orig)

    def test_points_depend_only_on_calibration(self):
        a=sample_points()
        self.assertEqual(len(a),len(np.unique(a,axis=0)))
        center=table+axes[:,2]*half[2]
        for xy in a:
            z=center[2]-axes[:2,2]@(xy-center[:2])/axes[2,2]
            loc=axes.T@(np.r_[xy,z]-table)
            self.assertTrue(np.all(np.abs(loc[:2])<half[:2]))

    @patch('rua_r08f.area._bank')
    def test_geometric_data_only(self,f):
        f.return_value={'checked':15}
        xy=list(table[:2]); c=table+axes[:,2]*half[2]
        z=c[2]-axes[:2,2]@(xy-c[:2])/axes[2,2]
        v=envelope(range(8),dict(requested_xy=xy,high_low_tcp_z=[z+.14,z+.043],height_parameter_m=.069))
        self.assertFalse(v['executed'])
        self.assertIsNone(v['dispatch_authorization'])
        self.assertAlmostEqual(f.call_args.args[-1],.043)


class Probe(unittest.TestCase):
    def test_batch_interface(self):
        a=local_actor('samples','journal','area')
        b=local_actor('samples','journal','batch')
        self.assertEqual(a.setup(),b.setup())
        self.assertEqual((a.writes,a.system),(b.writes,b.system))
        self.assertEqual(a.sim_class.__bases__,b.sim_class.__bases__)
        self.assertFalse(a.batch)
        self.assertTrue(b.batch)

    @patch('rua_r05m.placement_preview.point_scope')
    @patch('rua_r08f.area.envelope')
    def test_query_ownership(self,computed,scope):
        from copy import deepcopy
        point={'base_xy_m':[.2,.3],'nominal_clear':False}
        old=dict(snapshot_id='live',operation_number=2,executed=False,rows=[point,point])
        scope.return_value=({'table':1},0)
        computed.return_value={'checked':15}
        item=Reader(old)
        sim=NS(snap='live',ops=[1,2],locked=False,get_robot_state=lambda:dict(
            joint_state=dict(name=list(range(18)),position=list(range(18)))))
        args=dict(snapshot_id='live',points=[{},{}])
        call=lambda: item.call(sim,'placement_probes',args,{})
        self.assertIs(call(),old)
        item.batch=True
        for r in [dict(old,halted=True),dict(old,partial=True),dict(old,execution_unknown=True),
                  dict(old,operation_number=1),dict(old,snapshot_id='expired'),
                  dict(old,rows=[]),dict(old,rows=[point]),dict(old,executed=True),
                  dict(old,rows=[point,{'error':'no reading'}]),
                  dict(old,rows=[point,dict(point,nominal_clear=True)])]:
            item.orig=r
            self.assertIs(call(),r)
        item.orig=old
        sim.locked=True
        self.assertIs(call(),old)
        sim.locked=False
        computed.assert_not_called()
        scope.assert_not_called()
        orig=deepcopy(old)
        self.assertEqual(call(),dict(old,body_only_samples={'checked':15}))
        self.assertEqual(old,orig)
        computed.assert_called_once_with(list(range(9,17)),{'table':1})
        scope.assert_called_once_with(sim,.2,.3)
