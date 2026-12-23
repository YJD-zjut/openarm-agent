import unittest
from copy import deepcopy
from rua_r05.world_delta import WorldDeltaMixin
from rua_r05.duplex import DuplexSession


class Candidate(WorldDeltaMixin, DuplexSession):
    pass


def setup(cls):
    s = cls.__new__(cls)
    s.variant = 'conditional'
    s.snapshot = s.diagnostic = s.memory_path = None
    s.window46 = True
    s.readonly = False
    return s


class TestWorldDelta(unittest.TestCase):
    def setUp(self):
        self.s = setup(Candidate)
        self.st = dict(id='x', locked=False, status='confirmed', surface=0., base_z=0.,
                       eef=[.099137, -.070948, .096284], quat=[1,0,0,0],
                       contact_checks=dict(empty=False, supported=False, opposed_recent=True))
        self.a = dict(frame='world_delta', xyz_m=[0,0,.06], yaw_world_rad=0)

    def test_separate_options_and_no_default_mutation(self):
        for cls in (Candidate, DuplexSession):
            tools = {t['function']['name']: t['function'] for t in setup(cls).model_tools}
            for name in ('move', 'preview_move'):
                values = tools[name]['parameters']['properties']['frame']['enum']
                self.assertEqual(values.count('world_delta'), int(cls is Candidate))
        with self.assertRaises(ValueError):
            setup(DuplexSession).prepare_motion('move', self.a, self.st)

    def test_s012_rounded_state_different_commands_not_reinterpreted(self):
        before = deepcopy((self.st,self.a))
        t,c,n = self.s.prepare_motion('move', self.a, self.st)
        self.assertEqual(t['origin_world_m'], self.st['eef'])
        self.assertEqual(t['state_id'], 'x')
        self.assertEqual(c['xyz'][:2], self.st['eef'][:2])
        self.assertAlmostEqual(c['xyz'][2], .156284)
        for frame,z in [('world',.06),('current_tcp',.036284)]:
            _,other,_ = self.s.prepare_motion('move', dict(self.a,frame=frame), self.st)
            self.assertAlmostEqual(other['xyz'][2],z)
        self.assertEqual(before,(self.st,self.a))

    def test_checked_load_and_rotation_resolve_once(self):
        a = dict(frame='world_delta', xyz_m=[.01,-.01,.02],continuation='contact_checked',
                 orientation=dict(rotation_vector_rad=[0,0,.1],rotation_frame='tcp'))
        t,c,n = self.s.prepare_motion('move',a,self.st)
        absolute = dict(a,frame='world',xyz_m=[x+y for x,y in zip(self.st['eef'],a['xyz_m'])])
        _,ref,count = setup(DuplexSession).prepare_motion('move',absolute,self.st)
        self.assertEqual((c,n),(ref,count))
        with self.assertRaises(ValueError):
            self.s.prepare_motion('move',a,dict(self.st,contact_checks={'empty':True}))

    def test_rejections(self):
        for args,state in [({},dict(locked=True)),({},dict(status='unknown')),
                           (dict(snapshot_id='old'),{}),(dict(xyz_m=[False,0,0]),{}),
                           (dict(xyz_m=[0,0,float('nan')]),{}),(dict(xyz_m=[0,0,-2]),{})]:
            with self.subTest(args=args,state=state), self.assertRaises(ValueError):
                self.s.prepare_motion('move',dict(self.a,**args),dict(self.st,**state))

    def test_point_feedback_tracks_actual_motion_option(self):
        from types import SimpleNamespace
        import numpy as np
        from r01_a11 import point
        data = dict(agentview=np.zeros((384,384,3), dtype=np.uint8),
                    agentview_z=np.ones((384,384)), agentview_T=np.eye(4),
                    agentview_K=np.array([[200,0,192],[0,200,192],[0,0,1]]))
        answers = []
        for cls in (DuplexSession, Candidate):
            s = setup(cls)
            s.arm = SimpleNamespace(data=data)
            s.current = lambda: dict(id='x', time=1.)
            s.snapshot = dict(state_id='x', snapshot_id='s', eef=[.1,.2,.3], quat=[1,0,0,0])
            q = dict(snapshot_id='s',camera='agentview',x=190,y=190)
            a = point(s,q)
            meaning = a['types'].pop('world_delta_m')
            if cls is Candidate:
                self.assertIn('frame=world_delta', meaning)
                self.assertIn('current TCP', meaning)
                self.assertNotIn('no direct', meaning)
                self.assertIn('surface', meaning)
            else:
                self.assertEqual(meaning, 'world vector m; no direct move mode')
            np.testing.assert_allclose(np.add(s.snapshot['eef'],a['world_delta_m']),a['world_m'])
            answers.append(a)
            s.current = lambda: dict(id='y', time=2.)
            with self.assertRaisesRegex(ValueError,'stale_snapshot'):
                point(s,q)
        self.assertEqual(*answers)
