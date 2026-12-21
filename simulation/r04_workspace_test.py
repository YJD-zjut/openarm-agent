import unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock
from r04_workspace import Workspace, Route, composition_feedback, preview_scope
from r04_route import bends,Rotation,Session
import numpy as np


class Trace(unittest.TestCase):
    def test_retained(self):
        s=object.__new__(Workspace)
        s.arm=SimpleNamespace(run=SimpleNamespace(name='a'))
        s.records=[]
        s.event=Mock()
        s.source='self'
        r=dict(execution='X',status='partial',physical_feedback={'stop':'residual'})
        with patch.object(Route,'feedback',return_value=r):
            s.feedback('c',dict(execution='X'))
        r['physical_feedback'].clear()
        self.assertEqual(s.records[0]['physical_feedback'],{'stop':'residual'})
        self.assertEqual(s.records[0]['status'],'partial')
        self.assertEqual(s.records[0]['execution'],'X')

    def test_arcs(self):
        start=Rotation.from_rotvec([.1,-.1,.03])
        goal=Rotation.from_rotvec([0,3,0])
        a,b=bends(start,goal)
        for mid in (a,b):
            self.assertLess(((mid*start.inv())*mid*goal.inv()).magnitude(),1e-12)
        self.assertAlmostEqual((a*b.inv()).magnitude(),np.pi)
        self.assertEqual(bends(Rotation.identity(),Rotation.identity()),[])


class Composition(unittest.TestCase):
    def test_failed_suffix_retains_execution(self):
        child=dict(call_id='a',tool='move',status='motion_completed',execution='E')
        r=dict(status='read',components=[child],output=dict(error='refreshed path unresolved'))
        out=composition_feedback(r)
        self.assertEqual(out['status'],'partial')
        self.assertEqual(r['status'],'read')
        self.assertEqual(out['executed_components'][0]['execution'],'E')
        child['execution']='changed'
        self.assertEqual(out['executed_components'][0]['execution'],'E')
        for state in ('unknown','interrupted'):
            self.assertEqual(composition_feedback(dict(r,status=state))['status'],state)
        self.assertEqual(composition_feedback(dict(r,components=[dict(tool='observe',status='read')]))['status'],'read')
        self.assertEqual(composition_feedback(dict(r,output=dict(result=1)))['status'],'read')


class Preview(unittest.TestCase):
    def test_known_extent(self):
        p=dict(end=None,samples=59,expected=64,peak=dict(palm=0))
        r=dict(status='read',ref='p',prediction=p)
        a=preview_scope(r)
        self.assertFalse(a['preview_scope']['complete'])
        self.assertNotIn('preview_scope',r)
        self.assertIs(a['prediction'],p)
        self.assertEqual(a['status'],'read')
        self.assertTrue(preview_scope(dict(r,prediction=dict(p,end=dict(palm=0),samples=64)))['preview_scope']['complete'])
        self.assertNotIn('preview_scope',preview_scope(dict(status='not_started')))


class Delegation(unittest.TestCase):
    def test_search_before_execution_only(self):
        from copy import deepcopy
        r=object.__new__(Route)
        state=dict(id='S',steps=10,locked=False)
        r.current=lambda:deepcopy(state)
        r.unknown=False;r.event=Mock();r.rotation=Mock(return_value={'status':'read'})
        message='no sampled clear route found; other paths unknown'
        with patch.object(Session,'follow',side_effect=ValueError(message)):
            self.assertEqual(r.follow({'ref':'p','route':'auto'},Mock())['status'],'read')
        r.rotation.assert_called_once()
        for mode in ('called','changed','unknown','other_error'):
            r.rotation.reset_mock();r.unknown=False;state.update(id='S',steps=10)
            def fail(obj,a,invoke):
                if mode=='called':invoke('move',{})
                if mode=='changed':state['steps']=11
                if mode=='unknown':r.unknown=True
                raise ValueError('stale preview' if mode=='other_error' else message)
            with patch.object(Session,'follow',fail):
                with self.assertRaises(ValueError):r.follow({'ref':'p','route':'auto'},Mock())
            r.rotation.assert_not_called()
