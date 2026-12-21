import unittest
from types import SimpleNamespace
from r03g2_test import fake
from r03g_test import START
from r04b_pose_feedback import PoseFeedback,Tasks
from r03f_evidence import events

class Rotation(unittest.TestCase):
    def setUp(self):
        s=fake()
        s.__class__=PoseFeedback
        s.diagnostic=s.unknown=False
        s.window46=True
        s.current=lambda:dict(START,remaining_actor_steps=None,steps=0)
        s.snapshot=dict(state_id='a',snapshot_id='frame')
        s.arm=SimpleNamespace(data={'agentview_z':True})
        s.plans={}
        self.s=s

    def test_real_omissions(self):
        found=[]
        for tag in ('R04S203','R04S231'):
            log=events(tag)
            bad={e['call_id'] for e in log if e['kind']=='receipt' and e['result'].get('reason')=='invalid_contract'}
            for e in log:
                if e['kind']!='decision' or e['intent']['call_id'] not in bad:continue
                call=e['intent']
                r=self.s.actor(call['call_id'],call['name'],call['args'])
                self.assertEqual(r['status'],'not_started')
                self.assertIn('missing rotation',r['reason'])
                self.assertNotIn('execution',r)
                found.append(call['name'])
        self.assertEqual(found,['move','preview_move','preview_move'])
        self.assertFalse(self.s.plans)
        self.s.log.begin.assert_not_called()

    def test_prior_authority(self):
        s=self.s
        for name in ['move','preview_move']:
            f=next(t['function'] for t in s.model_tools if t['function']['name']==name)
            self.assertEqual(f['parameters']['oneOf'],[{'required':['yaw_world_rad']},{'required':['orientation']}])
        a=dict(frame='world',xyz_m=[0,0,.1])
        q=dict(quat_xyzw=START['quat'])
        for x in [dict(a,yaw_world_rad=0),dict(a,orientation=q)]:
            self.assertEqual(s.prepare_motion('move',x,START),Tasks.prepare_motion(s,'move',x,START))
        self.assertRaisesRegex(ValueError,'choose only one',s.prepare_motion,'move',dict(a,yaw_world_rad=0,orientation=q),START)
        self.assertRaisesRegex(ValueError,'motion_locked',s.prepare_motion,'move',a,dict(START,locked=True))
        st=dict(START,contact_checks=dict(empty=False,opposed_recent=True,supported=False))
        self.assertEqual(s.prepare_motion('lower_until_support',dict(xyz_m=a['xyz_m']),st)[1]['quat'],START['quat'])

    def test_qwen_render(self):
        import subprocess,json
        with open('r03c_data/R04S203/34.wire.refs') as f:
            w=json.load(f)
        w['tools']=self.s.model_tools
        encoded=subprocess.check_output(['/usr/bin/python3','r01_v2_count.py'],input=json.dumps(w).encode())
        prompt=json.loads(encoded)[0]
        self.assertEqual(prompt.count('oneOf'),2)
        self.assertEqual(prompt.count('Required: exactly one of yaw_world_rad and orientation.'),2)
