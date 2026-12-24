import json,unittest
from rua_r06.episodes import episodes


def tool(i,action='gripper'):
    return dict(role='tool',content=json.dumps(dict(execution=str(i),status='motion_completed',
        body=dict(id=str(i),steps=i,time=i*.5,status='confirmed',locked=False,eef=[i,0,0],contact_checks={}),
        physical_feedback=dict(accepted={} if action=='gripper' else dict(state_id=str(i-1)),
            request=dict(name=action,args={}),start_step=i-1,start_s=(i-1)*.5,end_step=i,end_s=i*.5,
            stop='motion_completed'))))


class EpisodeTests(unittest.TestCase):
    def test_handoff(self):
        hist=[tool(1),dict(role='assistant'),dict(role='user'),tool(2),tool(3),tool(4,'move')]
        view=episodes(hist,1,'task2','4')
        self.assertEqual([s[0] for s in view['samples']],['2','3','4'])
        self.assertEqual([s[-2] for s in view['samples']],[None,None,[1,0,0]])
        self.assertIsNone(episodes(hist,1,'task2','3'))
        self.assertIsNone(episodes(hist,2,'task2','4'))

    def test_unknown(self):
        bad=tool(1)
        bad['content']=bad['content'].replace('confirmed','unknown')
        self.assertIsNone(episodes([bad],0,'x','1'))
