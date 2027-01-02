"""Single writer, measured boundaries, no simulator integration."""
from types import SimpleNamespace
from copy import deepcopy
from unittest.mock import patch
import unittest
from .transport import TransferRoute,stage


class Body:
    log=SimpleNamespace(obs='0',decide=lambda *a:'decision1',inflight=False)
    arm=SimpleNamespace(wait_seconds=1,data=dict(steps=40))
    active_id='caller'
    active_task_event='t1'
    unknown=diagnostic=readonly=False
    deadline=float('inf')
    source='test'
    drop=None

    def __init__(self):
        self.records=[]
        self.calls=[]
        self.seen=set()
        self.x=dict(eef=[.1,-.2,.14],quat=[1.,0.,0.,0.],steps=40,id='x',status='confirmed',
               locked=False,contact_checks=dict(empty=False,supported=False,opposed_recent=True))
        self.snapshot=dict(snapshot_id='s',state_id='x')
        self.program_frames=[]
        self.extra=None

    def current(self):return deepcopy(self.x)
    def event(self,kind,**data):self.records.append(dict(kind=kind,**data))
    def prepare_motion(self,name,a,x):
        return None,dict(xyz=a['xyz_m'],quat=self.x['quat'],until_support=True),54
    def feedback(self,cid,r):return r

    def actor(self,cid,name,args):
        self.calls.append((name,args,self.active_id))
        self.seen.add(cid)
        if name=='observe':
            self.snapshot=dict(snapshot_id='fresh',state_id='x')
            return dict(status='read')
        self.extra=dict(name=name)
        self.x.update(steps=44,id='y',eef=[.056,.127,.139])
        if self.drop=='task':self.active_task_event='new'
        if self.drop=='unknown':self.unknown=True
        if self.drop=='hold':self.x['contact_checks'].update(opposed_recent=False)
        if self.drop=='lock':self.x['locked']=True
        status=self.drop if self.drop in ('partial','unknown','interrupted','not_started') else 'motion_completed'
        return dict(status=status,execution=cid,body=self.current())


class Session(TransferRoute,Body):pass


class TestRoute(unittest.TestCase):
    def setUp(self):
        self.s=Session()
        self.a=dict(xyz_m=[.055,.13,.02])
        self.call=lambda:self.s.actor('parent','lower_until_support',self.a)
        p=patch('rua_r08f.transport.preview',return_value=dict(status='unavailable'))
        p.start()
        self.addCleanup(p.stop)

    def test_measured_handoff_no_release(self):
        r=self.call()
        self.assertEqual(r['status'],'motion_completed')
        self.assertEqual([p['tool'] for p in r['components']],['move','lower_until_support'])
        high,end=self.s.calls
        self.assertEqual(high[1]['xyz_m'],[.055,.13,.14])
        self.assertEqual(end[1]['xyz_m'],[.056,.127,.02])
        self.assertEqual(high[2],end[2])
        self.assertEqual(self.s.active_id,'caller')
        self.assertEqual(len(self.s.program_frames),2)
        with self.assertRaises(ValueError):self.call()

    def test_explicit_direct_and_local(self):
        self.a['route']='direct'
        self.call()
        self.assertEqual(self.s.calls,[('lower_until_support',dict(xyz_m=self.a['xyz_m']),'caller')])
        self.s=Session()
        self.a=dict(xyz_m=[.11,-.2,.02])
        self.call()
        self.assertEqual(len(self.s.calls),1)

    def test_cancel_after_first(self):
        for stop in ('task','hold','lock','partial','unknown','interrupted','not_started'):
            self.s=Session()
            self.s.drop=stop
            status=self.call()['status']
            self.assertNotEqual(status,'motion_completed')
            self.assertEqual(len(self.s.calls),1)
            self.assertFalse(self.s._transferring)
            if stop=='unknown':self.assertEqual(status,'unknown')

    def test_rotation_and_criteria(self):
        x=self.s.current()
        cmd=dict(xyz=self.a['xyz_m'],quat=x['quat'],until_support=True)
        self.assertTrue(stage(x,cmd))
        self.assertIsNone(stage(x,dict(cmd,quat=[0.,0.,0.,1.])))
        self.assertIsNone(stage(x,dict(cmd,motion_criteria={})))

    def test_refresh(self):
        self.s.snapshot=None
        with patch('r01_short.view',return_value='view'):
            self.call()
        self.assertEqual(self.s.program_frames[0],'view')
        self.assertEqual(self.s.calls[0][0],'observe')
