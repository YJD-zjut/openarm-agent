import unittest,json
from unittest.mock import Mock,patch
from r03g2 import Session,fit
from r03g_test import START
from r01_a11 import PROMPT

def fake():
    s=Session.__new__(Session)
    s.variant='conditional'
    s.readonly=False
    s.saved={}
    s.snapshot=None
    s.source='self'
    s.event=Mock()
    s.log=Mock(inflight=False)
    s.seen=set()
    s.feedback=lambda cid,r:r
    s.history=[]
    return s

class Boundary(unittest.TestCase):
    def test_capacity(self):
        self.assertEqual([fit(n) for n in [28672,28673,32767]],[4096,4095,1])
        self.assertRaises(ValueError,fit,32768)
        s=fake()
        payload=dict(messages=[dict(role='system',content=PROMPT),dict(role='user',content='test')],tools=s.model_tools,max_tokens=4096)
        with patch('r03g2.count',return_value=28673):
            a,b=[s.prepare_context(payload,n) for n in (39999,40000)]
        self.assertEqual(a,b)
        self.assertEqual(a['max_tokens'],4095)
    def test_lower_preserves(self):
        s=fake()
        st=dict(START,contact_checks=dict(empty=False,opposed_recent=True,supported=False))
        a=dict(xyz_m=[0,0,.1])
        self.assertEqual(s.prepare_motion('lower_until_support',a,st)[1]['quat'],START['quat'])
        self.assertRaises(ValueError,s.prepare_motion,'lower_until_support',dict(a,xyz_m=[0,0,.3]),st)
    def test_progress(self):
        from r03g2_motion import progress
        def gap(x,w):return dict(target_minus_actual_world_m=[x,0,0],rotation_error_rad=w)
        self.assertTrue(progress({},gap(0,.16),gap(.001,.08)))
        self.assertTrue(progress({},gap(.01,.17),gap(.008,.08)))
        self.assertFalse(progress({},gap(.01,.17),gap(.012,.08)))
        self.assertFalse(progress({},gap(0,.16),gap(.004,.08)))
        self.assertFalse(progress({},gap(.01,.07),gap(.01,.07)))
    def test_historical_camera(self):
        s=fake()
        s.unknown=False
        s.diagnostic=None
        s.history=[dict(role='user',content=[dict(type='text',text='{"snapshot":{}}'),*[dict(type='image_url')]*2])]
        r=s.actor('v','recall',dict(index=0))
        self.assertTrue(r['historical'])
        self.assertTrue(s.extra['content'][0]['text'].startswith('Historical only.'))
        self.assertIsNone(s.snapshot)
    def test_long_hold_halts(self):
        s=fake()
        s.current=lambda:dict(START,steps=0)
        s.unknown=False
        s.actor=Mock(return_value=dict(status='unknown'))
        r=s.hold('h',dict(steps=70,reference='current_state'))
        self.assertEqual(r['status'],'unknown')
        self.assertEqual(s.actor.call_count,1)
        self.assertIsNone(s.held_reference)

class SweepTests(unittest.TestCase):
    def test_association(self):
        import numpy as np
        from types import SimpleNamespace as NS
        from scipy.spatial.transform import Rotation
        from r03g2_sweep import attached,PAD
        size=np.full((max(PAD)+1,3),.002)
        pos=np.zeros_like(size)
        pos[list(PAD),1]=[-.02,.02]
        m=NS(ngeom=len(size),geom_size=size)
        d=NS(geom_xpos=pos,geom_xmat=np.tile(np.eye(3).reshape(9),(len(size),1)))
        pts=np.array([[0,y,0] for y in np.linspace(-.018,.018,21)]+[[.025,0,0],[.5,0,0]])
        def bind(p,b):
            return attached(m,d,p,np.zeros(3),Rotation.identity(),np.full(3,-b),np.full(3,b))
        for b in (.03,1.):
            self.assertEqual(bind(pts,b).tolist(),[True]*21+[False]*2)
        self.assertFalse(bind(pts,.01).any())
        self.assertFalse(bind(pts[[0,-1]],1.).any())
    def test_mid_link(self):
        import numpy as np
        from types import SimpleNamespace as NS
        from scipy.spatial import cKDTree
        from r03g2_sweep import sweep_links
        m=NS(geom_dataid=[-1],geom_size=[np.full(3,.01)])
        d=NS(geom_xmat=[np.eye(3)],geom_xpos=[np.array([-.1,0,0])])
        tree=cKDTree([[0,0,0],[0,.015,0]])
        a=[(0,None,None)]
        _,prev=sweep_links(tree,m,d,a,{})
        d.geom_xpos[0][0]=.1
        self.assertEqual(sweep_links(tree,m,d,a,prev)[0],{'0':1})

class Drive(unittest.TestCase):
    def test_drive(self):
        from r01_a11_guard import reserve,precheck
        from r03re_window import command_allowed
        s=fake()
        for n in (0,-1,False,2.5,None):
            self.assertRaises(ValueError,s.prepare_motion,'gripper',dict(command='close',drive_steps=n),START)
        for n in (1,12,13):
            _,cmd,count=s.prepare_motion('gripper',dict(command='open',drive_steps=n),START)
            self.assertEqual(count,n)
            self.assertTrue(command_allowed(cmd,370,True))
            self.assertRaises(ValueError,command_allowed,cmd,10,False)
            self.assertRaises(ValueError,precheck,dict(empty=False,supported=False),cmd)
        self.assertEqual(reserve(dict(grip=1)),12)

class DepthChange(unittest.TestCase):
    def test_occluded_or_outside(self):
        import numpy as np
        from r03g2_sweep import newly_occupied
        p={c+n:a.copy() for c in ('agentview','robot0_eye_in_hand') for n,a in
           [('_K',np.eye(3)),('_T',np.eye(4)),('_z',np.full((3,3),1.))]}
        pts=np.array([[0.,0,.5],[0.,0,1.],[-1.,0,.5],[1.,1.,.5]])
        p['robot0_eye_in_hand_z'][2,2]=.4
        self.assertEqual(newly_occupied(pts,p,.003).tolist(),[True,False,False,False])
    def test_grazing(self):
        import numpy as np
        from r03g2_sweep import grazing
        pts=np.array([[i+.5,.5,1.] for i in range(4)])
        p={c+n:a.copy() for c in ('agentview','robot0_eye_in_hand') for n,a in
           [('_K',np.eye(3)),('_T',np.eye(4)),('_z',np.ones((1,4))),
            ('',np.array([[[10,20,40],[20,40,80],[20,40,80],[20,40,80]]]))]}
        seed=np.array([True,False,False,False])
        self.assertEqual(grazing(pts,~seed,seed,p).tolist(),[False,True,False,False])
        for c in ('agentview','robot0_eye_in_hand'):p[c][0,1]=[80,20,10]
        self.assertFalse(grazing(pts,~seed,seed,p).any())

class Resources(unittest.TestCase):
    def test_sandbox(self):
        from r03c import program
        def run(code,maxchars):
            return program(code,{},None,float('inf'),limits=(2,96,5,maxchars))
        self.assertIn('error',run("result='x'*65536",65536))
        self.assertEqual(len(run("result='x'*65536",70000)['result']),65536)
        self.assertIn('error',run('import os',65536))
    def test_history(self):
        from r03g2_context import directory
        last=dict(role='assistant',content='test')
        image=dict(role='user',content=[])
        p=dict(messages=[{}, {},dict(content='Historical references record. [{"index":2}]'),image,last])
        w=directory(p,[dict(role='system'),image,dict(role='tool'),last])
        self.assertEqual(w['messages'][-2:],[image,last])
        self.assertIn('2 through 2',w['messages'][2]['content'])
    def test_split_stop(self):
        s=fake()
        s.unknown=False
        s.current=lambda:START
        with patch('r03g_delegate.Sweep.actor',return_value=dict(status='partial',permission='read_only')) as action:
            r=s.long_move('long',dict(xyz=[0,.55,.2],quat=START['quat']))
            self.assertEqual(r['status'],'partial')
            self.assertEqual(action.call_count,1)

class ReleaseControl(unittest.TestCase):
    def test_modes(self):
        from r03re_window import command_allowed
        s=fake()
        _,c,n=s.prepare_motion('gripper',dict(command='open',release_control='zero_increment'),START)
        self.assertEqual(n,12)
        self.assertRaises(ValueError,command_allowed,c,10,False)
        for a in [dict(command='close',release_control='zero_increment'),dict(command='open',release_control='random')]:
            self.assertRaises(ValueError,s.prepare_motion,'gripper',a,START)

class ReleaseCarriage(unittest.TestCase):
    def test_actual_support(self):
        import numpy as np
        from r01_a11_guard import Track
        def frame(pair=True,shift=0.,table=False):
            return dict(fingers=[(14,19,True),(16,19,True)] if pair else [],
                        objects={19:dict(links=[1] if table else [],rel=[shift,0,0])})
        a=Track()
        a.body=19
        a.anchor=np.zeros(3)
        a.release_continuity='hand_or_table'
        self.assertIsNone(a.update(frame(),'release',False))
        self.assertFalse(a.facts['supported'])
        self.assertEqual(a.update(frame(pair=False),'release',False),'release support lost')
        self.assertEqual(a.update(frame(shift=.02),'release',False),'release support lost')
        b=Track()
        b.body=19;b.anchor=np.zeros(3)
        self.assertEqual(b.update(frame(),'release',False),'release support lost')

class SupportedOpen(unittest.TestCase):
    def test_scope(self):
        import numpy as np
        from r01_a11_guard import Track,reserve
        self.assertRaises(ValueError,reserve,dict(grip=-1,release_continuity='supported_open'))
        cmd=dict(grip=-1,release_continuity='supported_open',release_control='zero_increment')
        self.assertEqual(reserve(cmd),12)
        a=Track();a.body=19;a.release_continuity='supported_open'
        a.release_origin=np.zeros(3);a.release_span=.008
        def f(tcp):return dict(tcp=tcp,fingers=[],objects={19:dict(links=[],rel=[0,0,0],clearance=.0001)})
        self.assertIsNone(a.update(f([0,0,0]),'release',False))
        self.assertFalse(a.facts['supported'])
        self.assertEqual(a.update(f([0,0,.02]),'release',False),'release hand motion outside pad scope')

class ReleaseRegion(unittest.TestCase):
    def test_vertical_and_identity(self):
        from r01_a11_guard import Track
        import numpy as np
        a=Track();a.body=19;a.release_continuity='supported_open'
        a.release_origin=np.zeros(3);a.release_span=.008
        v=dict(tcp=[0,0,0],fingers=[],objects={19:dict(links=[],rel=[0,0,0],clearance=.02)})
        self.assertEqual(a.update(v,'release',False),'release object outside pad-height scope')
        v['objects'][19]['clearance']=.0001
        v['tcp']=[float('nan'),0,0]
        self.assertEqual(a.update(v,'release',False),'release hand motion outside pad scope')
        v['tcp']=[0,0,0];v['fingers']=[(14,21,True)]
        self.assertEqual(a.update(v,'release',False),'changed body')

class InitReceipt(unittest.TestCase):
    def test_none_command(self):
        from r01_d046 import partial
        self.assertFalse(partial(dict(cmd=None,source46='other',receipt={})))

class LoadedReceipt(unittest.TestCase):
    def test_recorded_receipt_faults(self):
        import json,copy
        from pathlib import Path
        from r01_d046 import partial,transferable
        p=Path('r03c_data/G2S40/control/audit.jsonl')
        a=next(x for x in map(json.loads,p.read_bytes().splitlines()) if x['error']=='endpoint_residual')
        self.assertTrue(partial(a) and transferable(a))
        for field,value in [('errors',['fault']),('late',['late']),('scans',1349)]:
            b=copy.deepcopy(a);b[field]=value
            self.assertFalse(partial(b))
        b=copy.deepcopy(a);b['samples'][50][3][0][1]=21
        self.assertFalse(partial(b))
        b=copy.deepcopy(a);b['state46']['carriage']['body']=21
        self.assertFalse(transferable(b))
        b=copy.deepcopy(a);b['state46']['track']['supported']=True
        self.assertFalse(transferable(b))

class WorkspaceBound(unittest.TestCase):
    def test_bound_not_model_argument(self):
        from r01_api import resolve
        from limits13 import bounds
        import numpy as np
        a=dict(frame='world',xyz_m=[0,0,.5],yaw_world_rad=0)
        self.assertRaises(ValueError,resolve,a,START)
        state=dict(START,workspace_upper_z=.9)
        self.assertEqual(resolve(a,state)['xyz'],a['xyz_m'])
        self.assertRaises(ValueError,resolve,dict(a,workspace_upper_z=2),START)
        self.assertRaises(ValueError,bounds,0,0,upper=float('inf'))
        self.assertRaises(ValueError,resolve,dict(a,xyz_m=[0,0,-.01]),state)
