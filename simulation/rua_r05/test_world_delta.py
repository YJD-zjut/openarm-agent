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
