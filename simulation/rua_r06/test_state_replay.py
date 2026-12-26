import unittest
from rua_r06.state_replay import Window


class TestWindow(unittest.TestCase):
    def test_late_compaction(self):
        w = Window()
        record = dict(id='1',kind='current_user_task',task='a')
        w.add(record)
        w.add(record)
        with self.assertRaises(ValueError):
            w.add(dict(record,task='conflict'))
        w.add(dict(id='2',kind='observation',steps=11,cameras=['eye']))
        old = w.snapshot()
        packet=w.delta()
        w.sent(packet,False)
        self.assertEqual(w.ack,0)
        w.add(dict(id='3',kind='research_followup',task='b'))
        w.sent(packet,True)
        self.assertEqual([x['id'] for x in w.delta()[2]],['3'])
        with self.assertRaises(ValueError):
            w.sent(packet,True)
        self.assertNotIn('frame',w.snapshot(old)[2])
        w.add(dict(id='4',kind='observation',steps=15,cameras=['arm']))
        w.add(dict(id='5',kind='observation',steps=13,cameras=['eye']))
        self.assertEqual(w.snapshot(old)[2]['frame']['source'],'4')
        self.assertEqual(w.snapshot(old)[2]['task']['instruction'],'b')
        with self.assertRaises(ValueError):
            w.snapshot((2,'foreign',{}))

    def test_contact_change_and_isolation(self):
        w = Window()
        def receipt(i,step,empty):
            return dict(kind='receipt',id=i,result=dict(execution=i,status='motion_completed',
                physical_feedback=dict(start_step=step-1, request=dict(name='move')),
                body=dict(status='confirmed',eef=[1,2,3],gap_m=.01,steps=step,time=.1*step,
                          contact_checks=dict(empty=empty))))
        r=receipt('a',8,False)
        w.add(r)
        base=w.snapshot()
        w.add(receipt('b',9,True))
        w.add(dict(r,id='b2'))
        w.add(dict(kind='isolated',id='c',receipt=dict(status='unknown',execution='c1',
            physical_feedback=dict(request={}),unverified_backend_report=dict(execution_permission=False,
            evidence=dict(reported_first='loss')))))
        w.add(dict(kind='research_followup',id='d',task='new'))
        self.assertEqual(w.snapshot(),w.snapshot(base))
        state=w.snapshot(base)[2]
        self.assertTrue(state['last_confirmed']['contact']['empty'])
        self.assertFalse(state['unresolved']['execution_permission'])
