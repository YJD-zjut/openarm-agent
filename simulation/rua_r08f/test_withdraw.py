"""Only evidence eligibility and history rebinding. No body or command creation."""
from unittest import TestCase

from .withdraw_check import no_motion,rebind,remember


class Scope(TestCase):
    def test_not_unknown(self):
        miss=dict(reason='bounded_transport_search_failed',attempt_id='a',
                  status='stopped',partial=False,halted=False,refresh_required=True,stages=[])
        stale=dict(error='stale_snapshot',dispatched=False)
        self.assertTrue(no_motion(miss))
        self.assertTrue(no_motion(stale))
        self.assertTrue(no_motion(dict(error='stale_snapshot',executed=False)))
        for v in (miss,stale):
            for key in ('halted','partial','execution_unknown'):
                self.assertFalse(no_motion(dict(v,**{key:True})))
        for v in (dict(miss,reason='collision_stop'),dict(miss,stages=['lower']),
                  dict(stale,attempt_id='old'),dict(stale,dispatched=True),{}):
            self.assertFalse(no_motion(v))

    def test_stale_stays_stale(self):
        seen={}
        for n in ('before','now'):
            remember(dict(snapshot_id=n),dict(snapshot_id=n+'-copy'),seen)
        cmd=dict(snapshot_id='before',x_m=0.41)
        self.assertEqual(rebind(cmd,seen),dict(cmd,snapshot_id='before-copy'))
        with self.assertRaises(KeyError):
            rebind(dict(snapshot_id='other'),seen)
        self.assertEqual(cmd['snapshot_id'],'before')
