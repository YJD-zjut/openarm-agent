import unittest
from unittest.mock import Mock
from r03g_motion import *
from r03c import program
from r01_a11_guard import reserve
from r03d_support import validate
from r03re_window import check_worker
from r03re_probe import Continuous
from r03g_open import CASES

START=dict(id='a',locked=False,status='confirmed',eef=[0,0,.2],quat=[1,0,0,0],surface=0,base_z=0)
class Interface(unittest.TestCase):
    def test_openness(self):
        s=Extended.__new__(Extended)
        s.variant='conditional'
        s.readonly=False
        self.assertIsNone(s.trial_tokens)
        self.assertIsNone(s.decision_slots)
        tools={t['function']['name']:t['function'] for t in s.model_tools}
        self.assertNotIn('remaining steps',str(tools))
        self.assertIn('orientation',tools['preview_move']['parameters']['properties'])
        self.assertIn('lower_until_support',tools['workspace']['description'])
        self.assertIn('motion_criteria',tools['lower_until_support']['parameters']['properties'])
        self.assertRaises(ValueError,check_worker,Mock(worker_flags=('--fs-load-375',)))
    def test_partial_axes(self):
        old=pose(START['quat'])
        for axis in ['closing_world','approach_world']:
            j=1 if axis=='closing_world' else 2
            got=orientation({axis:[1,0,0]},old)
            np.testing.assert_allclose(got.as_matrix()[:,j],[1,0,0],atol=1e-12)
        self.assertRaises(ValueError,orientation,dict(approach_world=[0,0,1]),old)
        self.assertRaises(ValueError,orientation,dict(approach_world=[0,0,1],closing_world=[0,0,1]),old)
        self.assertRaises(ValueError,orientation,dict(quat_xyzw=[0,0,0,0]),old)
    def test_frames(self):
        a=dict(frame='current_tcp',xyz_m=[0,0,.05],orientation=dict(rotation_vector_rad=[0,0,.2],rotation_frame='tcp'))
        t=resolve_pose(a,START,None)
        np.testing.assert_allclose(t['xyz'],[0,0,.15])
        np.testing.assert_allclose(pose(t['quat']).as_matrix(),(pose(START['quat'])*Rotation.from_rotvec([0,0,.2])).as_matrix())
        self.assertRaises(ValueError,resolve_pose,dict(a,frame='snapshot_tcp',snapshot_id='old'),START,None)
        self.assertRaises(ValueError,resolve_pose,dict(a,yaw_world_rad=0),START,None)
        self.assertRaises(ValueError,resolve_pose,a,dict(START,locked=True),None)
    def test_support(self):
        cmd=dict(xyz=[0,0,.07],quat=[1,0,0,0],until_support=True,motion_criteria=criteria(None))
        f=dict(empty=False,opposed_recent=True,supported=False)
        self.assertEqual(reserve(cmd),54)
        validate(cmd,START,f,1)
        self.assertRaises(ValueError,validate,cmd,START,dict(f,supported=True),1)
        self.assertRaises(ValueError,reserve,dict(cmd,motion_criteria={}))
    def test_workspace(self):
        for status in ('partial','unknown','interrupted','not_started'):
            fn=Mock(return_value=dict(status=status))
            result=program('call("move"); call("gripper")',{},fn,float('inf'))
            self.assertEqual(result['stop']['status'],status)
            self.assertEqual(fn.call_count,1)
        for code in ['import os','result=saved.__class__','result="x"*66000']:
            self.assertIn('error',program(code,{},None,float('inf')))

class Advancement(unittest.TestCase):
    def test_initial_regression(self):
        from r03g_probe import advance,move
        s=Mock(unknown=False)
        s.current.return_value=START
        cmd=dict(xyz=[.02,0,.2],quat=START['quat'])
        s.prepare_motion.return_value=(cmd,cmd,54)
        for gap,n in ((.05,1),(.02,1),(.01,2)):
            s.actor.reset_mock()
            s.actor.side_effect=[dict(status='partial',permission='new_check',resolved=cmd,
                target_minus_actual_world_m=[gap,0,0],rotation_error_rad=0),dict(status='motion_completed')]
            advance(s,move(cmd['xyz']))
            self.assertEqual(s.actor.call_count,n)

class Route(unittest.TestCase):
    def test_delegation(self):
        from r03g_delegate import Delegate,loaded,bounds,inside
        s=Delegate.__new__(Delegate)
        s.variant='conditional'
        s.readonly=False
        f=next(t['function'] for t in s.model_tools if t['function']['name']=='follow_plan')
        self.assertEqual(f['parameters']['properties']['route']['enum'],['auto','track','carry'])
        self.assertRaises(ValueError,bounds,dict(min_tcp_m=[0]*3,max_tcp_m=[0]*3))
        x=dict(START,contact_checks=dict(empty=False,supported=False,opposed_recent=True))
        self.assertTrue(loaded(x))
        for key in x['contact_checks']:
            self.assertFalse(loaded(dict(x,contact_checks=dict(x['contact_checks'],**{key:not x['contact_checks'][key]}))))
        s.plans={'r':dict(snapshot='old',args={})}
        s.current=Mock(return_value=x)
        s.snapshot=None
        s.check_binding=Mock(return_value=False)
        writer=Mock()
        self.assertRaises(ValueError,s.follow,dict(ref='r',route='carry',min_tcp_m=[0]*3,max_tcp_m=[1]*3),writer)
        writer.assert_not_called()
        self.assertEqual(inside(np.array([[0,0,1],[1,0,0]]),np.zeros(3),np.eye(3),[-1,-1,-1],[1,1,0]).tolist(),[False,True])

class ClockBinding(unittest.TestCase):
    def test_cross_profile(self):
        from r03re_window import bind,FLAG,CLOCK
        from r03re_probe import config
        import tempfile,json
        from pathlib import Path
        bind(config('E02',paced=True),'E02',True,True,0,True,375,True,True,False)
        self.assertRaises(ValueError,bind,config('E05',paced=True),'E05',True,True,0,True,375,True,True,False)
        with tempfile.TemporaryDirectory() as tmp:
            arm=Mock(worker_flags=(CLOCK,),isolated_r01=True,window46=True,run=Path(tmp))
            for clock in [None,75]:
                (arm.run/'re_window.json').write_text(json.dumps(dict(ignore_done=True,open_steps=True,clock_step=clock)))
                for flag in [FLAG,CLOCK]:
                    arm.worker_flags=(flag,)
                    if (flag==CLOCK)==(clock==75):check_worker(arm)
                    else:self.assertRaises(ValueError,check_worker,arm)

class Shift(unittest.TestCase):
    def test_dispatch(self):
        from r03g_duplex import delta_goal,dispatch
        a={'delta_m':[-.03,0,0]}
        for x in ([.05,0,.05],[.01,0,.1]):
            state=dict(START,eef=x,contact_checks=dict(empty=False,supported=False,opposed_recent=True))
            target=delta_goal(state,a)
            self.assertAlmostEqual(target['xyz_m'][0],x[0]-.03)
            self.assertEqual(target['xyz_m'][2],x[2])
            self.assertEqual(target['orientation']['quat_xyzw'],START['quat'])
            s=Mock(unknown=False)
            s.current.return_value=state
            self.assertEqual(dispatch(s,dict(epoch=1,call=['id','shift_world',a]),2,'GS17'),'cancelled')
            s.actor.assert_not_called()
        self.assertRaises(ValueError,delta_goal,START,dict(delta_m=[True,0,0]))

class Swept(unittest.TestCase):
    def test_midpoint(self):
        from r03g_delegate import swept,cKDTree
        R=Rotation.identity()
        a,b=(np.zeros(3),R),(np.array([.04,0,0]),R)
        tree=cKDTree([[.02,0,0],[.02,0,.1]])
        self.assertEqual(swept(tree,a,b,np.full(3,.01))[0],1)

class LiveReader(unittest.TestCase):
    def test_frame_phase(self):
        from unittest.mock import patch
        from r03g_live import first
        from r01_short import tools
        for info in ({},{'capture_step':81}):
            wire=dict(messages=[dict(content='Panda. Select one next'),dict(content='')],tools=deepcopy([tools[i] for i in (0,2,3)]))
            with patch('r03g_live.request') as fn:
                first(None,wire,info,1,0)
                fn.assert_called_once_with(None,wire,info,1,0,open_context=True)
            self.assertEqual('pauses' in wire['messages'][0]['content'],bool(info))
            self.assertNotIn('remaining steps',str(wire))
