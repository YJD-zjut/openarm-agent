from copy import deepcopy
from unittest import TestCase
from .clearance_view import view
from .event_window import summary
from .test_clearance_view import examples


def pair(partial=True):
    guard=dict(locked=False,operation_number=2,run_id='r',sim_s=3.)
    r=dict(attempt_id='a',operation_number=2,execution_guard_state=guard,halted=False,
           status='stopped',partial=partial,refresh_required=True,
           body_measurement=dict(operation_number=2,sim_time=3.),
           intent=dict(dummy=3),observation_before='source')
    if partial:
        r.update(stages=['approach'],reason='visual_target_changed',
                 surface_tracking=dict(last=dict(status='invalidated')),
                 motion_readback=dict(start_s=1.,end_s=3.,start_slider_mm=40.,
                 delta_base_mm=[0.,25.,0.],observed_end=dict(tcp_base_m=[0.,.3,.5],slider_mm=40.)))
    else:
        r.update(stages=[],reason='ik_unreachable',
                 actual_base=dict(translation_m=[0.]*3,rotation_vector_rad=[0.]*3))
    c=dict(id='one',tool='execute_grasp_attempt' if partial else 'execute_robot_action',
           result=r,images=0)
    old=dict(status='interrupted',components=[c],halted=False,execution_unknown=False,
             output=dict(error='subcall halted',stop=dict(id='one',status='stopped')))
    a=dict(attempt_id='b',operation_number=3,status='completed',partial=False,halted=False,
           motion_readback=dict(start_s=3.,end_s=4.))
    new=dict(status='program_returned',components=[dict(id='two',tool='execute_robot_action',result=a)],
             output=dict(result='done'),halted=False,execution_unknown=False)
    return old,new


class TestEventWindow(TestCase):
    def test_consequences(self):
        for partial in (False,True):
            old,new=pair(partial)
            copy=deepcopy((old,new))
            q=summary('r','first',old,new)
            b=q['components'][0]['result']
            a=old['components'][0]['result']
            for k in ('status','reason','stages','partial','refresh_required','intent','attempt_id'):
                self.assertEqual(b[k],a[k])
            self.assertEqual(q['output'],old['output'])
            self.assertEqual(b.get('motion_readback'),a.get('motion_readback'))
            self.assertEqual((old,new),copy)
            self.assertEqual(b['next_attempt'],'b')
            self.assertIsNone(summary('other','first',old,new))

    def test_unproven_outcome_is_untouched(self):
        for partial in (False,True):
            for patch in [dict(status='unknown'),dict(execution_unknown=True),dict(halted=True),
                          dict(reason='collision_stop'),dict(partial=not partial),dict(stages=['lift']),
                          dict(refresh_required=False)]:
                old,new=pair(partial)
                old['components'][0]['result'].update(patch)
                self.assertIsNone(summary('r','first',old,new))
            for patch in [dict(status='stopped'),dict(operation_number=4),dict(attempt_id='a'),
                    dict(partial=True),dict(dispatched=False),dict(halted=True),dict(execution_unknown=True),
                    dict(motion_readback=dict(start_s=3.001,end_s=4.))]:
                old,new=pair(partial)
                new['components'][0]['result'].update(patch)
                self.assertIsNone(summary('r','first',old,new))
            old,new=pair(partial)
            old['components'][0]['result']['execution_guard_state']['locked']=True
            self.assertIsNone(summary('r','first',old,new))

    def test_crop_to_crop_keeps_motion_and_visual_evidence(self):
        def miss(i,start,end):
            v,_=pair()
            a=v['components'][0]['result']
            a.update(reason='wrist_visibility',attempt_id=str(i),operation_number=i,
                     wrist_evidence=dict(snapshot_id='eye',descent_started=False),
                     archived_frames=[dict(camera='d435',snapshot_id='eye',sim_s=end)])
            a['motion_readback'].update(start_s=start,end_s=end)
            a['execution_guard_state'].update(operation_number=i,sim_s=end)
            a['body_measurement'].update(operation_number=i,sim_time=end)
            return v
        old=miss(1,2.,4.)
        latest=miss(2,4.,5.)
        r=summary('r','first',old,latest)['components'][0]['result']
        self.assertTrue(r['partial'])
        self.assertEqual(r['next_status'],'stopped')
        self.assertEqual(r['wrist_evidence']['snapshot_id'],'eye')
        self.assertEqual(r['motion_readback']['start_s'],2.)
        for k,v in [('snapshot_id','other'),('descent_started',True)]:
            bad=deepcopy(latest)
            bad['components'][0]['result']['wrist_evidence'][k]=v
            self.assertIsNone(summary('r','first',old,bad))

    def test_mixed_frames(self):
        snap,v=examples()
        xy=v['rows'][0]['base_xy_m']
        v['base_tcp_m']=[.5,0.,.48]
        p=v['rows'][0]['request']
        p.update(frame='base_offset',x_m=-.2)
        with self.assertRaises(ValueError):view(v,snap,'key')
        out=view(v,snap,'key',offsets=True)
        row=out['rows'][0]
        self.assertEqual(row['base_xy_m'],xy)
        self.assertEqual(row['requested_base_offset_m'],[-.2,0.])
        self.assertNotIn('requested_base_offset_m',out['rows'][1])
        v['base_tcp_m'][0]+=.001
        with self.assertRaises(ValueError):view(v,snap,'key',offsets=True)

    def test_same_geometry_and_permissions(self):
        from .desktop import local_actor
        def build(window):
            return local_actor('samples',window,'clearance','framed_pair',workspace='coder')
        base=build('current_window')
        alt=build('event_window')
        self.assertFalse(base.event_window)
        self.assertTrue(alt.event_window)
        self.assertEqual(base.setup(),alt.setup())
        self.assertEqual(base.system,alt.system)


class TestMeasured(TestCase):
    def test_requires_confirmed_partial(self):
        from .event_window import measured_stop
        stopped,_=pair()
        self.assertEqual(measured_stop('r',stopped),2)
        self.assertIsNone(measured_stop('other',stopped))
        self.assertIsNone(measured_stop('r',pair(False)[0]))
        for change in ({'execution_unknown':True},{'halted':True},{'partial':False},{'stages':[]},
                       {'motion_readback':None},{'attempt_id':None},{'operation_number':True}):
            bad=deepcopy(stopped)
            bad['components'][0]['result'].update(change)
            self.assertIsNone(measured_stop('r',bad))
        broken=deepcopy(stopped)
        broken['components'][0]['result']['execution_guard_state']['sim_s']+=.001
        self.assertIsNone(measured_stop('r',broken))
        broken=deepcopy(stopped)
        broken['components'][0]['result']['execution_guard_state']['locked']=True
        self.assertIsNone(measured_stop('r',broken))
        stopped['components'].insert(0,dict(id='bad',result=dict(status='unknown')))
        self.assertIsNone(measured_stop('r',stopped))

    def test_preserves_interface(self):
        from .desktop import local_actor
        def build(mode):
            return local_actor('samples',mode,'observed','live_carry',workspace='coder')
        old,new=build('event_window'),build('measured_window')
        self.assertFalse(old.measured_window)
        self.assertTrue(new.measured_window)
        self.assertTrue(new.event_window)
        self.assertEqual(old.setup(),new.setup())
        self.assertEqual(old.methods,new.methods)
        self.assertEqual(old.system,new.system)
