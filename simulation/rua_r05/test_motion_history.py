import json
import unittest
from unittest.mock import Mock,patch
from rua_r05.motion_history import comparison,expand


def record(i):
    return dict(status='motion_completed',execution='episode/'+str(i),
        body=dict(status='confirmed',locked=False,steps=i,time=i*.5,
                  id=str(i),eef=[0,0,i*.02],contact_checks={}),
        physical_feedback=dict(accepted=dict(state_id=str(i-1)),
            request=dict(name='move'),start_step=i-1,start_s=(i-1)*.5,
            end_step=i,end_s=i*.5,stop='motion_completed'))


class Motion(unittest.TestCase):
    def test_verified_pair(self):
        a,b=record(1),record(2)
        self.assertEqual(comparison([a,b])['tcp_delta_world_m'],[0,0,.02])
        self.assertIsNone(comparison([a,record(3)]))
        for k in ('unknown','not_started'):
            self.assertIsNone(comparison([a,dict(b,status=k)]))
        for k,v in [('status','unknown'),('locked',True),('time',0),('eef',[0,float('nan'),1])]:
            self.assertIsNone(comparison([a,dict(b,body=dict(b['body'],**{k:v}))]))
        b['physical_feedback']['accepted']['state_id']='wrong'
        self.assertIsNone(comparison([a,b]))

    @patch('r01_v2_count.count',return_value=12000)
    def test_capacity_and_order(self,count):
        s=Mock(unknown=False,readonly=False,diagnostic=False)
        s.log.id=""
        s.log.op=2
        history=[dict(role='tool',content=json.dumps(record(n))) for n in (1,2)]
        w=dict(messages=[dict(role='system'),dict(role='user'),
             dict(role='user',content='Historical directory only.\nsheet'),*history],max_tokens=24000)
        out=expand(s,w,history)
        self.assertTrue(out['messages'][2]['content'].endswith('\nsheet'))
        self.assertEqual(out['messages'][3:],history)
        self.assertEqual(out['max_tokens'],20760)
        count.return_value=30000
        self.assertIs(expand(s,w,history),w)
        count.reset_mock()
        s.log.op=3
        self.assertIs(expand(s,w,history),w)
        s.log.op=2
        for k in ('unknown','readonly','diagnostic'):
            setattr(s,k,True)
            self.assertIs(expand(s,w,history),w)
            setattr(s,k,False)
        count.assert_not_called()
