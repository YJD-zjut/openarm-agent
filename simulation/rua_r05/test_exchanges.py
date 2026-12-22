"""Synthetic evidence integrity checks, no model, controller or dispatch."""
import json
from pathlib import Path
import unittest
from rua_r05.exchanges import unique,panda,verify_openarm
from r01_reconcile import digest


class Links(unittest.TestCase):
    def test_ambiguous_or_unfinished(self):
        with self.assertRaises(ValueError):
            unique([dict(id='a'),dict(id='a')],'id')
        with self.assertRaises(ValueError):
            panda([dict(id='a',kind='start')],[])

    def test_attempt_binding(self):
        a=dict(run_id='one',operation_number=0)
        b=dict(run_id='one',operation_number=1)
        fb=dict(operation_number=1,attempt_id='x',status='completed',partial=False,
                observation_before='obs',intent={'ref':5},halted=False)
        op=dict(fb,actual_before=a,actual_after=b,tool='place')
        call=dict(name='place',arguments=json.dumps(fb['intent']))
        self.assertEqual(verify_openarm(Path('one'),op,call,fb)['execution'],'x')
        for k,v in [('attempt_id','y'),('partial',True),('observation_before','new')]:
            with self.assertRaises(ValueError):
                verify_openarm(Path('one'),op,call,dict(fb,**{k:v}))
        with self.assertRaises(ValueError):
            verify_openarm(Path('wrong'),op,call,fb)
        with self.assertRaises(ValueError):
            verify_openarm(Path('one'),op,dict(call,arguments='{}'),fb)

    def test_receipt_and_command_binding(self):
        cmd={'grip':1}
        audit=dict(receipt=dict(execution='x'),cmd=cmd)
        proof=dict(command_hash=digest(cmd),audit_hash=digest(audit),execution='x')
        result=dict(operation_number=1,status='interrupted',execution='x')
        log=[dict(kind='observation',id='o'),
             dict(kind='g2_intent',id='c',cid='call',tool='gripper',args={}),
             dict(kind='decision',id='d',intent=dict(name='gripper',call_id='call'),source='self',observation='o'),
             dict(kind='authorized',id='a',decision='d'),
             dict(kind='execution',id='x',observation='o',decision='d'),
             dict(kind='dispatch',id='s',execution='x',cmd=cmd),
             dict(kind='boundary',id='b',execution='x',proof=proof),
             dict(kind='effect',id='e',execution='x',result=result),
             dict(kind='experience',id='h',execution='x',decision='d',observation='o',
                  status='interrupted',operation=1,receipt_hash=digest(result)),
             dict(kind='end',id='t')]
        self.assertEqual(panda(log,[audit])['x']['status'],'interrupted')
        with self.assertRaises(ValueError):
            panda(log,[dict(audit,cmd={'grip':0})])
        with self.assertRaises(ValueError):
            panda(log[:3]+log[4:],[audit])
        result['reason']='altered'
        with self.assertRaises(ValueError):
            panda(log,[audit])
