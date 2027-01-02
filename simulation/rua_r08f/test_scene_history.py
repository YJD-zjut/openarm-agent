import io
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
import numpy as np
from PIL import Image
from .scene_history import History,detection,attach
from .upstream.streamrua.perception import TargetROIChangeGate
from .task_window import summary
from .desktop import local_actor


MASK=(np.array([0,1]),np.array([2,3]))


def patch(x):
    return dict(top=[x,0.,.35],rgb=[3.,6.,200.])


def rgb(x):
    return np.full((14,16,3),x,np.uint8)


def png(x):
    b=io.BytesIO()
    Image.fromarray(rgb(x)).save(b,format='PNG')
    return b.getvalue()


def fixture():
    w=SimpleNamespace(source='anchor',
        anchors=[(patch(x),SimpleNamespace(index=i),MASK,None) for i,x in enumerate([.44,.20])])
    h=History(w,(rgb(0),),1.)
    row=dict(evidence_id='b',sim_s=2.,co_moving=[(0,0)],other_changes=[(1,1)],
             candidates=[dict(index=i,current=i)for i in (0,1)])
    return h,row


def compare(change=None,values=(.38,.30)):
    h,row=fixture()
    if change:row.update(change)
    h.observe((rgb(110),),row,[patch(x) for x in values],[MASK,MASK])
    return h.summarize(lambda k:png(0 if k=='anchor' else 110))


class TestSceneHistory(TestCase):
    def test_evidence_is_temporal_and_survives_task_projection(self):
        v,info=compare()
        self.assertEqual(info['tracks'],1)
        a=v['changes'][0]
        self.assertEqual(a['before_mm'],[200.,0.,350.])
        self.assertEqual(a['after_mm'],[300.,0.,350.])
        self.assertEqual(a['evidence_id'],'b')
        self.assertEqual(v['anchor_s'],1.)
        self.assertEqual(a['at_s'],2.)
        self.assertTrue(v['historical'])
        c=dict(tool='place_on_support',id='x',result=dict(scene_changes=deepcopy(v)))
        self.assertEqual(summary('p',dict(status='program_returned',components=[c]))['calls'][0]['scene_changes'],v)

    def test_no_motion_or_missing_anchors_is_unknown(self):
        for args in (dict(co_moving=[]),dict(co_moving=[(0,0),(1,1)]),
                     dict(other_changes=[]),dict(other_changes=[(0,0)]),
                     dict(candidates=[dict(index=0,current=0)])):
            self.assertIsNone(compare(args)[0])
        self.assertIsNone(compare(values=(.38,.2))[0])
        # Beyond the library's association range is a new track.
        self.assertIsNone(compare(values=(.38,.55))[0])

    def test_continuous_small_shift_is_opt_in_and_requires_fresh_samples(self):
        def evidence(last,*,enabled=True,missing=False,other=(),second=.210):
            h,r=fixture()
            h.report_tracks=enabled
            r['other_changes']=list(other)
            h.observe((rgb(110),),r,[patch(.39),patch(.210)],[MASK,MASK])
            if missing:h.add((rgb(110),),'gap',2.5,[],[],[])
            if last:
                h.observe((rgb(110),),dict(r,evidence_id='c',sim_s=3.),
                          [patch(.36),patch(second)],[MASK,MASK])
            return h.summarize(lambda key:png(0 if key=='anchor' else 110))[0]
        self.assertIsNone(evidence(False))
        self.assertIsNone(evidence(True,enabled=False))
        self.assertIsNone(evidence(True,missing=True))
        self.assertIsNone(evidence(True,second=.20))
        self.assertIsNone(evidence(True,second=.235))
        v=evidence(True)['changes'][0]
        self.assertEqual(v['first_sample']['evidence_id'],'b')
        self.assertEqual(v['evidence_id'],'c')
        self.assertEqual(v['source_index'],1)
        self.assertNotIn('first_sample',evidence(True,other=[(1,1)])['changes'][0])

    def test_broken_chronology_or_images(self):
        for row in (dict(sim_s=1.),dict(evidence_id='anchor')):
            with self.assertRaises(ValueError):compare(row)
        h,_=fixture()
        with self.assertRaises(ValueError):h.summarize(lambda _:png(77))

    def test_no_reuse_on_another_action_or_lock(self):
        runtime=SimpleNamespace(landing_attempt='stale')
        for v in (dict(attempt_id='stale',halted=True),dict(attempt_id='other'),{},
                  dict(attempt_id='stale',execution_unknown=True)):
            self.assertIs(attach(runtime,'id',v),v)

    def test_change_is_not_a_robot_command(self):
        h,row=fixture()
        h.add((rgb(5),),'b',1.2,[],[],[])
        h.add((rgb(5),),'c',2.1,[],[],[])
        v,info=h.summarize(lambda k:png(0 if k=='anchor' else 5))
        self.assertEqual(info['changed_frames'],3)
        self.assertIsNone(v)
        self.assertEqual(detection(0,patch(.3),MASK)['mask_bbox_px'],(2,0,3,1))
        self.assertEqual(TargetROIChangeGate().heartbeat_s,.5)

    def test_preference_is_user_scoped_and_never_reveals_schedule(self):
        from .fixtures import PREFERRED
        def make(task):
            a=local_actor('samples','linked_window','observed',task,workspace='coder')
            cfg,tools,text,_=a.setup()
            return a.system,cfg,tools,text,a.methods
        long=make('preferred_long')
        self.assertEqual(long,make('preferred_short'))
        regular=make('record_long')
        self.assertEqual(long[:3],regular[:3])
        self.assertEqual(long[4],regular[4])
        self.assertEqual(long[3].replace(' My preferred spot is Base XY (0.355, -0.037) metres, but another clear spot is fine.',''),regular[3])
        self.assertNotEqual(PREFERRED['preferred_long'],PREFERRED['preferred_short'])
        for fixture in ('aware_long','aware_short','level_long','level_short'):
            self.assertEqual(long,make(fixture))
        self.assertEqual(regular,make('aware_record'))
        offset=make('offset_long')
        self.assertEqual(offset,make('offset_short'))
        self.assertEqual(long,make('depth_long'))
        self.assertEqual(long,make('depth_short'))
        self.assertEqual(long[:3],offset[:3])
        self.assertEqual(long[4:],offset[4:])
        self.assertEqual(long[3].replace('(0.355, -0.037)','(0.330, -0.020)'),offset[3])

    def test_only_new_fixture_is_enabled(self):
        def make(task):
            return local_actor('samples','linked_window','observed',task,workspace='coder')
        a,b=make('area_long'),make('record_long')
        self.assertFalse(a.scene_history)
        self.assertFalse(b.report_tracks or make('aware_long').level_sampling)
        c=make('level_long')
        self.assertTrue(c.report_tracks and c.level_sampling and c.scene_history and c.observed_sweep)
        self.assertTrue(b.scene_history and b.landing_area)
        self.assertEqual(a.system,b.system)
        self.assertEqual(a.setup()[2],b.setup()[2])
