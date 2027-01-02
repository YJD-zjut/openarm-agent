import json
from copy import deepcopy
from unittest import TestCase
from .test_event_window import pair
from .cell_view import compact
from .clearance_view import project
from .rolling_window import roll
from .task_window_probe import session


def inputs():
    stop,new=pair()
    old=stop['components'][0]['result']
    old.update(sequence=['x'*1024],actual_base={'translation_m':[.01,.08,.00]})
    old['stages']=['carry']
    old['reason']='carry_interrupted_for_new_instruction'
    stop['components'][0]['tool']='place_on_support'
    snap=dict(snapshot_id='camera',clock=dict(sample_s=3.5,source='simulation'),
              tcp_position_base_m=dict(x=.4,y=0.,z=.35),measured_slider_m=.025,
              operation_number=2,body_measurement=dict(sim_time=3.5,operation_number=2))
    new['components']=[dict(id='two',tool='get_robot_snapshot',images=2,result=snap)]
    return stop,new


def tools(values):
    return [dict(role='tool',tool_call_id=str(i),content=compact(v))for i,v in enumerate(values)]


def run(a,b):
    original=deepcopy((a,b))
    changed=[]
    output=tools([a,b])
    roll('r',[(0,'0',a),(1,'1',b)],output,changed)
    assert original==(a,b) and output[1]==tools(original)[1]
    return changed,json.loads(output[0]['content'])


class TestRolling(TestCase):
    def test_partial_in_the_past_stays_partial(self):
        a,b=inputs()
        changed,v=run(a,b)
        self.assertEqual(changed,['0'])
        self.assertEqual(v['full_receipt'],'0')
        self.assertEqual(v['output'],a['output'])
        self.assertEqual(v['status'],'interrupted')
        r=v['components'][0]['result']
        self.assertTrue(r['partial'] and r['historical'] and r['refresh_required'])
        for key in ('intent','stages','actual_base','reason','attempt_id','status','halted','operation_number'):
            self.assertEqual(r[key],a['components'][0]['result'][key])
        self.assertEqual(r['full_receipt'],'one')
        self.assertEqual(r['motion_readback']['slider_mm'],40.)
        self.assertEqual(r['motion_readback']['delta_base_mm'],[0.,25.,0.])
        self.assertEqual(r['observed_end_s'],3.)
        self.assertIs(r['locked_at_end'],False)
        self.assertNotIn('sequence',r)

    def test_keep_when_insufficient(self):
        for patch in (dict(halted=True),dict(execution_unknown=True),dict(status='unknown'),
                      dict(partial=False),dict(error='unknown'),dict(dispatched=False),
                      dict(motion_readback=None),dict(stages=[])):
            a,b=inputs()
            a['components'][0]['result'].update(patch)
            self.assertEqual(run(a,b),([],a))
        for k,v in [('locked',True),('run_id','x'),('sim_s',3.1),('operation_number',True)]:
            a,b=inputs()
            a['components'][0]['result']['execution_guard_state'][k]=v
            self.assertEqual(run(a,b),([],a))
        for k,v in [('clock',dict(sample_s=2.)),('operation_number',1),('measured_slider_m',None),
                    ('tcp_position_base_m',{}),('snapshot_id',''),('execution_unknown',True)]:
            a,b=inputs()
            b['components'][0]['result'][k]=v
            self.assertEqual(run(a,b),([],a))
        for t in [2.5,3.]:
            a,b=inputs()
            r=b['components'][0]['result']
            r['clock']['sample_s']=r['body_measurement']['sim_time']=t
            self.assertEqual(run(a,b),([],a))
        for c in ('full_receipt','review_snapshot','review_feedback'):
            a,b=inputs()
            a['components'].insert(0,dict(id='prior',tool=c,result=dict()))
            self.assertEqual(run(a,b),([],a))
        a,b=inputs()
        b['components'].append(dict(id='after',tool='place_on_support',result=dict(attempt_id='z')))
        self.assertEqual(run(a,b),([],a))

    def test_exact_id_arguments_and_results(self):
        hist=[]
        for v in tools(inputs()):
            f=dict(name='workspace',arguments=compact(dict(code='x=2')))
            hist.extend([dict(role='assistant',tool_calls=[dict(id=v['tool_call_id'],function=f)]),v])
        s=session(hist)
        def apply():
            return project(hist,hist,s.receipts,s.issued,run='r',rolling=True)
        self.assertEqual(apply()[1],['0'])
        s.issued['1']['arguments']['code']='x=0'
        self.assertEqual(apply(),(hist,[]))
        s=session(hist)
        s.receipts['one']={}
        self.assertEqual(apply(),(hist,[]))
        s=session(hist)
        s.receipts['0']['output']['stop']['id']='wrong'
        self.assertEqual(apply(),(hist,[]))

    def test_identical_interface(self):
        from .desktop import local_actor
        def build(mode):
            return local_actor('samples',mode,'observed','live_carry',workspace='coder')
        old,new=build('measured_window'),build('rolling_window')
        self.assertTrue(new.measured_window and new.rolling_window and not old.rolling_window)
        self.assertEqual(old.setup(),new.setup())
        self.assertEqual(old.system,new.system)
        self.assertEqual(old.methods,new.methods)
