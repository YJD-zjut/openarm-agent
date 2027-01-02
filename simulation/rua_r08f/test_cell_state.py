"""Real isolated Python and notebook owner. No robot or model."""
import json
import unittest
from .session_probe import Stateful
from .test_stream import events


class State(unittest.TestCase):
    def setUp(self):
        self.s=Stateful([dict(function=dict(name=k)) for k in ('workspace','step')])
        self.s.asset_sources=True
        self.s.live_statements=False
        self.n=0

    def send(self,code,key='echo'):
        self.n+=1
        name=str(self.n)
        packet=json.dumps(dict(key=key,code=code))
        source=(r.replace(b'"completion"',('"s'+name+'"').encode()) for r in events(packet,cid=name))
        return self.s.submit(self.n,source)[0]

    def test_globals_and_trailing_value(self):
        self.send("x=21\nsaved['first']=x\nx")
        out=self.send("2*x")
        self.assertEqual(out['output']['result'],42)
        self.assertEqual(self.s.saved,dict(first=21,echo=42))
        self.assertEqual(self.s.cell_variables,dict(x=21))
        self.assertEqual(self.s.asset_writers['first'][1]['call_id'],'1')
        self.assertEqual(self.s.asset_writers['echo'][1]['call_id'],'2')
        self.assertEqual(len(self.s.select('cell_state')),2)

    def test_alias_persists_as_data_not_as_current_output(self):
        self.s.output_alias=True
        self.assertEqual(self.send("out={'step':1}\nout")['output']['result'],{'step':1})
        self.assertEqual(self.send("a=out['step']+1\na")['output']['result'],2)
        self.assertIsNone(self.send("a=4")['output']['result'])
        self.assertEqual(self.send('out')['output']['result'],{'step':1})
        self.assertEqual(self.send('out=out\n3')['output']['result'],{'step':1})
        self.assertEqual(self.send('if False:\n    out=3\n4')['output']['result'],4)
        self.assertEqual(self.send('if False:\n    result=3\n4')['output']['result'],4)
        self.assertIsNone(self.send('out=3\nresult=None\n4')['output']['result'])
        self.assertEqual(self.send('[out for out in [1,2]]')['output']['result'],[1,2])

    def test_alias_does_not_bury_current_read_even_after_side_effect(self):
        self.s.output_alias=True
        self.send('out=100')
        calls=[]
        def actor(*args):
            calls.append(args)
            return dict(status='read',value=len(calls))
        self.s.actor=actor
        out=self.send('r=call("step")\nsaved["fresh"]=r\nr')
        self.assertEqual(len(calls),1)
        self.assertEqual(out['output']['result'],dict(status='read',value=1))
        self.assertEqual(self.s.saved['fresh'],self.s.saved['echo'])
        self.assertEqual(self.s.cell_variables['out'],100)

    def test_equal_overwrite_wins_and_updates_writer(self):
        self.send("saved['echo']=7\n8")
        r=self.send("saved['echo']=7\n9")
        self.assertEqual(self.s.saved['echo'],7)
        self.assertEqual(r['output']['result'],9)
        self.assertEqual(self.s.asset_writers['echo'][1]['call_id'],'2')

    def test_nested_and_unshared_across_boundary(self):
        self.send("x=[1]\nsaved['list']=x\nx")
        self.send("saved['list'].append(2)\nx.append(3)\n0")
        self.assertEqual(self.s.saved['list'],[1,2])
        self.assertEqual(self.s.cell_variables['x'],[1,3])
        self.assertEqual(self.s.asset_writers['list'][1]['call_id'],'2')
        self.assertEqual(self.s.select('cell_state')[0]['changes']['saved']['list'],[1])

    def test_refused_height_is_explained_on_actual_halted_child(self):
        from r03f_clearance import ClearanceFeedback
        from .panda_probe import Base
        class Refused(Base):
            def actor(self,cid,k,a):
                return self.feedback(cid,dict(status='not_started',reason='outside_body_or_support_clearance'))
            def current(self):
                return dict(id='old',locked=False,status='confirmed',base_z=0.,surface=0.,workspace_upper_z=.93)
        class Trial(ClearanceFeedback,Stateful,Refused):pass
        self.s=Trial([dict(function=dict(name=k)) for k in ('workspace','move')])
        self.s.live_statements=False
        out=self.send('r=call("move",frame="world",xyz_m=[-.091,-.034,.012],yaw_world_rad=0.)')
        stop=out['output']['stop']
        self.assertEqual(stop['status'],'not_started')
        self.assertEqual(stop['clearance_check']['allowed_world_z_m'],[.015,.93])
        self.assertEqual(stop['clearance_check']['requested_world_z_m'],.012)
        self.assertEqual(stop['clearance_check']['state_id'],'old')
        self.assertFalse(self.s.saved or self.s.context_call)
        self.assertIsNone(out['components'][0]['execution'])

    def test_late_exception_does_not_erase_real_child(self):
        self.s.actor=lambda *a:dict(status='motion_completed',execution='one')
        r=self.send("x=call('step')\nsaved['bad']=x\n1/0")
        self.assertEqual(r['status'],'partial')
        self.assertFalse(self.s.saved or self.s.cell_variables)
        self.assertEqual(r['executed_components'][0]['execution'],'one')

    def test_stopped_and_unknown(self):
        for status in ('not_started','partial','unknown'):
            self.s.actor=lambda *a:dict(status=status)
            r=self.send("x=1\nsaved['x']=x\ncall('step')")
            self.assertEqual(r['status'],status)
            self.assertFalse(self.s.saved or self.s.cell_variables)

    def test_rebinding_or_private_access(self):
        for code in ('saved={}','_echo=4','call=1','_get=5'):
            self.assertIn('error',self.send(code)['output'])
        self.assertFalse(self.s.saved or self.s.cell_variables)

    def test_finite_json_only(self):
        self.send("z=2")
        ret=self.send("z=call\ns=range(3)\nr=(0,2)\n17")
        self.assertCountEqual(ret['output']['not_persisted'],['z','s','r'])
        self.assertEqual(self.s.cell_variables,{})
        self.assertIn('error',self.send("z")['output'])
        self.assertEqual(self.s.saved['echo'],17)

    def test_no_ambiguous_saved_keys(self):
        for code in ("saved[1]=2\nx=1\n4","saved['k']={2:0,'2':3}\n4",
                     "saved['a']=1e999\n4","a=[]\na.append(a)\nsaved['cycle']=a\n4"):
            self.assertIn('state_error',self.send(code)['output'])
        self.assertFalse(self.s.saved or self.s.cell_variables)

    def test_state_frame_limit_keeps_result_and_prior_data(self):
        self.s.sandbox_limits=(2,96,5,512)
        self.send("x=4\n9")
        msg=self.send("x=5\nsaved['big']='x'*800\n18")['output']
        self.assertEqual(msg['result'],18)
        self.assertIn('state_error',msg)
        self.assertEqual(self.s.cell_variables,dict(x=4))
        self.assertEqual(self.s.saved,dict(echo=9))
        self.assertEqual(self.s.asset_writers['echo'][1]['call_id'],'1')
