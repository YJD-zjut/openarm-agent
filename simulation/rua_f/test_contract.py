import unittest
from rua_f.evidence import assessment,feedback
from rua_f.loads import channels


class Contract(unittest.TestCase):
    def test_historical(self):
        for trial,stop in [('ES16','finished'),('A04/F07','collision_stop')]:
            r=assessment(trial=trial,actual={'released':True},strict=False,
                         actor='developer' if trial=='ES16' else 'mixed',stop=stop,intent=True)
            self.assertIsNone(r['safety'])
            self.assertFalse(r['registered'])
            self.assertTrue(r['intent'])
            self.assertIsNone(r['training_label'])

    def test_visibility(self):
        r=feedback(sample_id='run/0',time_s=0,contacts=dict(left=True,right=True),
                   opening_m=.04,tcp_m=(0,0,.1))
        self.assertIsNone(r['load_transfer'])
        self.assertNotIn('force_N',r)
        self.assertIsNone(channels({},[0,0,1]))

    def test_opposed(self):
        pair=[dict(role='hand',force_N=[x,0,0],on_target_normal=[x,0,0]) for x in [-1,1]]
        c=channels(dict(contacts=pair),[0,0,1])
        self.assertEqual(c.tolist(),[0,0,0,2])

    def test_repeat(self):
        import json
        from rua_f.receipt_probe import compact,expand
        def msg(i,flag,number=1):
            return dict(role='tool',tool_call_id=str(i),content=json.dumps(dict(
                attempt_id='a',operation_number=number,body=[.1,.2],halted=flag)))
        w=dict(messages=[msg(1,False),msg(2,False),msg(3,True),msg(4,True,2)])
        c,idx=compact(w)
        self.assertEqual(idx,[1])
        self.assertEqual(json.loads(expand(c,idx)['messages'][1]['content']),
                         json.loads(w['messages'][1]['content']))

    def test_effect(self):
        from rua_f.score import relation
        for released,table,position,stop,want in (
            (True,False,True,False,False),(False,True,True,False,False),
            (True,True,True,False,True),(True,True,True,True,None),
            (True,None,True,False,None),(True,True,False,False,False)):
            self.assertIs(relation(released=released,table_only=table,position_ok=position,
                                   interrupted=stop),want)
