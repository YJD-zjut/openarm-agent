"""Frozen permissions, body and visible inputs across the optical controls."""
from unittest import TestCase
from rua_r08m.foundation.indicator import SignalMaterial
from .routing import PROFILES,TASK,CUSTODY,WINDOW,LATER,CURRENT
from .desktop import local_actor


class Routing(TestCase):
    def test_identical_question_no_selection_or_reset(self):
        reference=local_actor('visual','journal','batch','ordinary',False,True)
        original=reference.setup()
        for name,case in PROFILES.items():
            for mode,defer in (('visual',False),('visual',True),('samples',False),('live',False),('serial',False)):
                with self.subTest(name=name,mode=mode,defer=defer):
                    actor=local_actor(mode,'journal','batch',name,defer,mode=='visual')
                    self.assertEqual(actor.system,reference.system)
                    self.assertEqual(actor.writes,reference.writes)
                    self.assertEqual(actor.case,case)
                    self.assertIs(actor.sim_class.__bases__[0],SignalMaterial)
                    self.assertEqual([t.__name__ for t in actor.sim_class.__mro__[2:]],
                                     [t.__name__ for t in reference.sim_class.__mro__])
                    cfg,tools,t,limit=actor.setup()
                    self.assertEqual((cfg,tools,limit),(original[0],original[1],original[-1]))
                    self.assertEqual(t,TASK if name.startswith("delivery-") else CURRENT if name.startswith("latest-") else CUSTODY)
                    self.assertEqual(actor.signal_window,LATER if name.startswith(("later-","latest-")) else WINDOW)
                    self.assertNotIn('block0',t)
                    self.assertNotIn('block1',t)
                    self.assertNotIn(case,t)
                    self.assertNotIn('0.7',t)
                    self.assertNotIn('grasp_attempt',t)

    def test_unregistered(self):
        with self.assertRaises(KeyError):
            local_actor(fixture='delivery-answer')
