"""Optical cue and no-write controls, no simulator steps or model requests."""
import base64
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
from .spot import nominate,images
from .upstream.frame_diff import SceneChangeMonitor

OLD=[90]*3
NEW=[190]*3
SID='3'*32


class Cue(unittest.TestCase):
    def test_static_correspondence_and_no_colour_rule(self):
        bad=1000*SceneChangeMonitor().depth_jump_m
        self.assertEqual(nominate(dict(patches=[
            [0,5],[3,4,0.,OLD,OLD],[3,4,bad,OLD,NEW],[3,4,-bad,NEW,OLD],
            [3,4,0,NEW,OLD],[3,4,1,OLD,NEW],[0,0,0,NEW,OLD]])),[4,5])
        self.assertEqual(nominate(None),[])
        # Different chroma, similar luminance: an expected miss.
        self.assertEqual(nominate(dict(patches=[[2,2,0,[200,0,0],[0,102,0]]])),[])

    def test_no_wrong_run_or_reversed_time(self):
        with TemporaryDirectory() as p:
            r=Path(p)
            (r/(SID+'d415.png')).write_bytes(b'old')
            v=dict(sim_s=2.,reprojected=dict(snapshot=SID,at_s=1.))
            anchor=NS(sid=SID,run=r.name,ts=1.,camera='d415')
            q=[dict(text='d415'),dict(type='image_url',image_url=dict(url='new'))]
            x=images(r,anchor,v,q)
            self.assertEqual(base64.b64decode(x[1]['image_url']['url'].split(',')[1]),b'old')
            self.assertEqual(x[3],q[1])
            for change in (dict(ts=2),dict(run='other'),dict(camera='d435'),dict(sid='2'*32)):
                with self.assertRaises(ValueError):
                    images(r,NS(**{**vars(anchor),**change}),v,q)
            with self.assertRaises(ValueError):
                images(r,anchor,dict(v,sim_s=0.),q)

    def test_only_first_match_and_no_capture_substitution(self):
        from rua_r08m.foundation.native import Native
        with TemporaryDirectory() as p:
            root=Path(p)
            (root/(SID+'d415.png')).write_bytes(b'old')
            anchor=NS(sid=SID,run=root.name,ts=0.,camera='d415')
            sim=NS(run=root,ops=[dict(operation_number=1,attempt_id='a')],stages=[],d=NS(time=0.))
            actor=NS(watch_visual=True,light_visual=True,defer_visual=True)
            stub=Native.__new__(Native)
            log=[]
            stub.__dict__.update(actor=actor,sim=sim,mode='visual',primary={},instructions=['probe'],
                emit=lambda name,**kw: log.append(name),timeline=NS(period=.5,anchor=anchor,measure=None),
                active=dict(start_s=0,operation=1,cid='k',tool='move',args={}),samples=[],future=None)
            def expose(s,c,a,label,**kw):
                seen=NEW if s.d.time>=1 else OLD
                pub=dict(evidence_id=str(s.d.time),sim_s=s.d.time,
                    reprojected=dict(snapshot=SID,at_s=0.,patches=[[2,3,0,OLD,seen]]))
                return dict(public=pub),[dict(type='text',text='d415'),
                     dict(type='image_url',image_url=dict(url=str(s.d.time)))]
            with patch('rua_r08m.foundation.native.exposure',side_effect=expose):
                for t in (.5,1.,1.5):
                    sim.d.time=t
                    stub.progress()
                    if t==.5:
                        self.assertIsNone(stub.future)
            self.assertEqual(log,['early_exposure','stream_exposure','surface_read','stream_exposure'])
            self.assertEqual(stub.active['capture']['sim_s'],.5)
            self.assertEqual(stub.active['proposal_source']['sim_s'],1.)
            self.assertEqual(stub.future['tools'],[])
            self.assertEqual(stub.future['messages'][-1]['content'][-1]['image_url']['url'],'1.0')
            self.assertEqual(len(stub.samples),3)
