from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
from .probe_table import table,preflight
from .rolling_window import relative_error
from .landing_options import attach


class ProbeTable(TestCase):
    def test_same_angle_outcomes_and_original_references(self):
        packet=dict(snapshot_id='w',executed=False,dispatch_authorization=None,full_receipt='p',
            checks=[dict(result='blocked',first_predicted_pair=['a','b',i*.01],
                         lower_tcp_above_table_m=.041) for i in range(8)]+[dict(result='nominal_clear')],
            rows=[dict(nominal_clear=True,base_xy_m=[.3,0.],
                       yaw_deg_check_index0=[[i,i]for i in range(9)]),
                  dict(error='no_geometry',request=dict(x=.4))])
        old=deepcopy(packet)
        x=table(packet)
        self.assertEqual(x['checks'],[['blocked','a','b'],['nominal_clear']])
        self.assertEqual(x['rows'][0]['yaw_deg_check_index0'],[[i,0]for i in range(8)]+[[8,1]])
        self.assertEqual(x['rows'][1],packet['rows'][1])
        self.assertEqual(x['full_receipt'],'p')
        self.assertEqual(packet,old)
        for field,value in (('executed',True),('dispatch_authorization','a'),('error','bad')):
            q=dict(old,**{field:value})
            self.assertIs(table(q),q)
        old['rows'][0]['nominal_clear']=False
        self.assertIs(table(old),old)
        packet['checks'][0]['unsupported_field']=False
        self.assertIs(table(packet),packet)

    def test_keep_full_data_unless_needed_and_shorter(self):
        q=dict(messages=['raw'])
        with patch('rua_r08f.probe_table.compress',return_value=(['draft'],['parent'])) as fn:
            for n in (None,100,50):
                self.assertIs(preflight('s',[1],q,100,lambda _:n)[0],q)
            fn.assert_not_called()
            for n in (None,-1,150,151):
                it=iter((150,n))
                self.assertIs(preflight('s',[1],q,100,lambda _:next(it))[0],q)
            counts=iter((150,90))
            draft,r=preflight('s',[1],q,100,lambda _:next(counts))
            self.assertEqual(draft['messages'],['draft'])
            self.assertEqual(q['messages'],['raw'])
            self.assertEqual(r,dict(limit=100,before=150,after=90,parents=['parent']))

    def test_only_exact_measured_residual(self):
        p=dict(frame='base',translation_m=[0.,0.,.1],rotation_vector_rad=[0.,0.,0.])
        r=dict(status='completed',intent=dict(p,action='move_relative'),actual_delta=p,
               stages=['relative'],motion_readback={'start_s':2.},error=dict(distance_m=0.,angle_rad=0.))
        def valid(v):return relative_error(dict(tool='execute_robot_action',result=v))
        self.assertTrue(valid(r))
        for key,bad in (('error','failed'),('reason','endpoint_error'),('status','stopped'),
                        ('error',dict(distance_m=1.,angle_rad=0.)),('stages',[]),
                        ('actual_delta',dict(p,frame='tool'))):
            self.assertFalse(valid(dict(r,**{key:bad})))

    def test_unconfirmed_receipt_has_no_new_query(self):
        s=NS(locked=True)
        runtime=NS(sim=s,terminal=None,owner=NS(isolated=False,busy=False))
        for value in ({},dict(attempt_id='a',reason='visible_surface_entered_landing_area',partial=True),
                     dict(execution_unknown=True),dict(halted=True)):
            self.assertIs(attach(runtime,'k',value),value)

    def test_options_do_not_change_tools_or_user_input(self):
        from .desktop import local_actor
        def build(f,mode):
            a=local_actor('samples',mode,'observed',f,workspace='coder')
            return a.setup(),a.methods,a.system
        baseline=build('offset_long','linked_window')
        for f in ('options_short','options_long'):
            self.assertEqual(build(f,'table_window'),baseline)
