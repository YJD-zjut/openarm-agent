from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

import r04b_live as live
from rua_r05.matched_watch import CASES, Matched
from rua_r05.__main__ import select
from r03g2_test import fake
from r03g_test import START


class TestMatched(unittest.TestCase):
    def test_factorial(self):
        self.assertEqual(Counter(CASES.values()),Counter((c,m) for c in live.FLAGS
                                                        for m in ('serial','live')))
        self.assertEqual(select(['panda-watch','R05D026']),('rua_r05.matched_watch',['R05D026']))

    def test_inherited_watch_validation(self):
        x=fake()
        x.__class__=Matched
        x.spec=dict(pixel=[11,21],rgb=[1,2,3])
        a=dict(frame='world',xyz_m=[0,0,.1],orientation=dict(quat_xyzw=START['quat']))
        _,cmd,_=x.prepare_motion('move',a,START)
        self.assertEqual(x.spec,cmd['watch_pixel'])
        x.spec=dict(pixel=[384,21],rgb=[1,2,3])
        with self.assertRaises(ValueError):
            x.prepare_motion('move',a,START)

    def check_offer(self,mode,watch,matched):
        spec=dict(pixel=[11,21],rgb=[1,2,3])
        packet=dict(epoch=1,call=['c','shift_world',{}],source=dict(step=10),ready_ns=1)
        d=[-.03,0.,0.]
        call=(packet,'watch',dict(delta=d,spec=spec)) if watch else (packet,'shift',d)
        with TemporaryDirectory() as tmp, patch.object(live,'ask',return_value=call), \
             patch.object(live,'replay'),patch.object(live,'wait',side_effect=lambda s,f,n:f.result()), \
             patch.object(live,'airborne',return_value=dict(steps=81)), \
             patch.object(live,'shift',return_value=False) as send:
            s=Mock(arm=SimpleNamespace(run=Path(tmp)))
            live.trial(s,mode,False,feedback=True,matched_watch=matched)
            send.assert_called_once()
            return send.call_args.args[-1]

    def test_no_forced_delegation_or_legacy_change(self):
        for mode in ('serial','live'):
            self.assertIsNone(self.check_offer(mode,False,True))
            self.assertEqual(self.check_offer(mode,True,True),dict(pixel=[11,21],rgb=[1,2,3]))
        self.assertIsNone(self.check_offer('serial',True,False))
        self.assertIsNotNone(self.check_offer('live',True,False))

    def test_same_pretransfer_scheduling_and_revision_handoff(self):
        from threading import Event
        for mode in ('live','serial'):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                run=Path(tmp)
                lift=Event()
                review=Event()
                state=dict(steps=81,eef=[0,0,.2])
                returned=dict(steps=85,eef=[-.01,0,.2])
                spec=dict(pixel=[11,21],rgb=[1,2,3])
                p=dict(epoch=1,call=['one','shift_world',{}],source=dict(step=10),ready_ns=1)
                def ask(root,n,step,*args,**kw):
                    if n==1:
                        return p,'watch',dict(delta=[-.03,0,0],spec=spec)
                    self.assertEqual(step,83)
                    review.set()
                    return dict(ready_ns=2,epoch=2,call=['two','shift_world',{}]),'shift',[.03,0,0]
                original=live.pending
                def pending(*args):
                    self.assertTrue(lift.is_set())
                    return original(*args)
                def send(session,origin,cid,d,watch):
                    self.assertEqual(origin,state)
                    if cid=='one':
                        self.assertEqual(watch,spec)
                        (run/'frame-83.npz').touch()
                        if mode=='live':
                            self.assertTrue(review.wait(2))
                        else:
                            self.assertFalse(review.is_set())
                        return dict(status='partial',reason='visual_revocation')
                    self.assertEqual((cid,d,watch),('two',[.03,0,0],None))
                    return dict(status='motion_completed')
                s=Mock(arm=SimpleNamespace(run=run))
                s.actor.return_value=dict(status='motion_completed')
                with patch.object(live,'ask',side_effect=ask),patch.object(live,'pending',side_effect=pending), \
                     patch.object(live,'replay',side_effect=lambda *_:lift.set()), \
                     patch.object(live,'wait',side_effect=lambda s,f,n:f.result()), \
                     patch.object(live,'airborne',side_effect=[state,returned,returned,returned]), \
                     patch.object(live,'shift',side_effect=send) as writer:
                    live.trial(s,mode,False,feedback=True,matched_watch=True)
                    self.assertEqual(writer.call_count,2)
