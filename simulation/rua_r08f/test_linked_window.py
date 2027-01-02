from copy import deepcopy
from unittest import TestCase
import json
from .test_event_window import pair
from .test_rolling_window import inputs,tools
from .linked_window import stationary,before_write
from .rolling_window import roll
from .desktop import local_actor


def refusal(n,placement=False):
    a,_=pair(False)
    c=a['components'][0]
    r=c['result']
    c['id']=a['output']['stop']['id']='stop'+str(n)
    r.update(attempt_id='attempt'+str(n),operation_number=n,measured_slider_m=.025,
             intent=dict(action='move_relative',after_operation=n-1),
             measured_base=dict(frame='base',unit='m',delta_x=0.,delta_y=0.,delta_z=0.))
    r['actual_base']=dict(frame='base',**r['actual_base'])
    T=[[1.,0.,0.,.4],[0.,1.,0.,0.],[0.,0.,1.,.35],[0.,0.,0.,1.]]
    r['body']=dict(start_tcp=deepcopy(T),end_tcp=deepcopy(T),stage_errors=[],slide_m=.025)
    axes={k:row[:3] for k,row in zip('xyz',T)}
    r['body_measurement']=dict(sim_time=3.5,operation_number=n,tcp_axes_in_base=axes)
    r['execution_guard_state']=dict(run_id='r',sim_s=3.5,operation_number=n,locked=False,
        new_capture=False,executed=False,dispatch_authorization=None,body_measurement=dict(
            run_id='r',sim_s=3.5,operation_number=n,joint_state=dict(position=[1.]*7+[.025]),
            tcp_pose=dict(T_base_tcp=deepcopy(T))))
    if placement:
        c['tool']='place_on_support'
        r.update(reason='bounded_transport_search_failed',
                 intent=dict(snapshot_id='camera',after_operation=n-1,x_m=.3,y_m=0.))
        snap=inputs()[1]['components'][0]
        snap['result']['body_measurement']['tcp_axes_in_base']=deepcopy(axes)
        a['components'].insert(0,snap)
    return a


def apply(a,b,linked=True):
    orig=deepcopy((a,b))
    out=tools([a,b])
    changed=[]
    roll('r',[(0,'0',a),(1,'1',b)],out,changed,linked=linked)
    assert orig==(a,b) and out[1]==tools([a,b])[1]
    return changed,json.loads(out[0]['content'])


class TestLinked(TestCase):
    def test_equal_encoders_two_distinct_attempts(self):
        a,b=refusal(2),refusal(3)
        b['components'][0]['result']['reason']='planned collision'
        self.assertFalse(apply(a,b,False)[0])
        ids,v=apply(a,b)
        self.assertEqual(ids,['0'])
        self.assertEqual(v['output'],a['output'])
        r=v['components'][0]['result']
        self.assertEqual(r['full_receipt'],'stop2')
        self.assertEqual(r['tcp_position_base_m'],dict(x=.4,y=0.,z=.35))
        for k in ('status','stages','partial','attempt_id','reason','actual_base','intent','operation_number'):
            self.assertEqual(r[k],a['components'][0]['result'][k])

    def test_unknown_locked_moving_disagreeing_stays(self):
        for key,value in [('halted',True),('execution_unknown',True),('partial',True),
                          ('reason','operational_failure'),('motion_readback',dict(start_s=1.)),
                          ('measured_slider_m',.028),('stages',['lift']),('refresh_required',False)]:
            a=refusal(2)
            a['components'][0]['result'][key]=value
            self.assertIsNone(stationary('r',a))
            self.assertFalse(apply(a,refusal(3))[0])
        for key,value in [('locked',True),('operation_number',True),('run_id','s'),
                          ('sim_s',4.),('executed',True),('dispatch_authorization','new')]:
            a=refusal(2)
            a['components'][0]['result']['execution_guard_state'][key]=value
            self.assertFalse(apply(a,refusal(3))[0])
        a,b=refusal(2),refusal(3)
        self.assertFalse(apply(a,refusal(4))[0])
        b['components'][0]['result']['execution_guard_state']['body_measurement']['joint_state']['position'][0]=.4
        self.assertFalse(apply(a,b)[0])
        a['components'][0]['result']['body']['start_tcp'][0][3]+=.01
        self.assertIsNone(stationary('r',a))

    def test_camera_before_refusal_only_closes_earlier_packet(self):
        a=inputs()[0]
        b=refusal(3,True)
        self.assertEqual(before_write(b,stationary('r',b)),(2,3.5))
        self.assertFalse(apply(a,b,False)[0])
        ids,v=apply(a,b)
        self.assertEqual(ids,['0'])
        self.assertTrue(v['components'][0]['result']['partial'])
        for key,val in [('snapshot_id','other'),('measured_slider_m',.04),('operation_number',1),
                        ('clock',dict(sample_s=4.,source='simulation'))]:
            stale=deepcopy(b)
            stale['components'][0]['result'][key]=val
            self.assertFalse(apply(a,stale)[0])

    def test_explicit_profile(self):
        def build(mode):
            return local_actor('samples',mode,'observed','area_long',workspace='coder')
        self.assertFalse(build('rolling_window').linked_window)
        self.assertTrue(build('linked_window').linked_window)
        self.assertTrue(build('linked_window').rolling_window)
