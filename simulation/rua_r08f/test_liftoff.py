from unittest import TestCase
from .liftoff import decide


class LiftoffTest(TestCase):
    def setUp(self):
        self.base=dict(touching=True,paired=True,departed=False,clearance=-.0000003,
                       shift=.0001,closing=.0004,tau=.020,width=.001)

    def test_interaction(self):
        self.assertEqual(decide(**self.base),(False,None))
        v=dict(self.base,touching=False)
        self.assertEqual(decide(**dict(v,clearance=.000005)),(False,None))
        self.assertEqual(decide(**dict(v,clearance=.002)),(True,None))
        self.assertEqual(decide(**dict(self.base,departed=True))[1],'returned_after_separation')

    def test_distinct_physical_hazards_and_invalid_signals(self):
        for change,reason in [(dict(paired=False),'unpaired'),(dict(clearance=-.002),'deep'),
                              (dict(shift=.006),'drag'),(dict(closing=.1),'inward_motion'),
                              (dict(clearance=float('nan')),'unknown'),(dict(tau=0),'unknown')]:
            self.assertEqual(decide(**dict(self.base,**change))[1],reason)

    def test_scoped_binding_preserves_configuration(self):
        from .desktop import local_actor
        from .liftoff import SourceSupport
        def build(profile,scene='framed_pair'):
            return local_actor('samples','current_window',profile,scene,workspace='coder')
        original=build('seeded')
        candidate=build('departure')
        self.assertFalse(issubclass(original.sim_class,SourceSupport))
        self.assertTrue(issubclass(candidate.sim_class,SourceSupport))
        self.assertEqual(original.setup(),candidate.setup())
        self.assertEqual(original.system,candidate.system)
        with self.assertRaises(ValueError):build('departure','ordinary')
