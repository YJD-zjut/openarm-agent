import unittest
from copy import deepcopy
from rua_r06.reconcile import bind


class Timing(unittest.TestCase):
    def setUp(self):
        self.ev=[dict(kind=k,execution='a',wall_ns=n) for k,n in [('dispatch',1),('boundary',10)]]
        self.c=[dict(kind='pacing_boundary',execution='a'),dict(kind='publish',step=5,sim=.25,ns=6)]
        src=dict(body='Panda',run='r',step=5,sim_s=.25,received_ns=7,capture_ns=5)
        self.r=[dict(kind='attach',ns=2,run='r'),dict(kind='queued',source=src,ns=8),dict(kind='detach',frames=1)]

    def test_late_not_lost(self):
        self.assertTrue(bind(self.ev,self.c,self.r)[0]['before_receipt'])
        self.r[1].update(ns=15)
        self.r[1]['source']['received_ns']=13
        self.assertFalse(bind(self.ev,self.c,self.r)[0]['before_receipt'])

    def test_reject_inconsistent(self):
        for x in (self.ev[:1],self.ev+self.ev[-1:]):
            with self.assertRaises(ValueError):bind(x,self.c,self.r)
        for mod in (dict(capture_ns=7),dict(run='x'),dict(received_ns=4),dict(sim_s=.26)):
            rows=deepcopy(self.r)
            rows[1]['source'].update(mod)
            with self.assertRaises(ValueError):bind(self.ev,self.c,rows)
        with self.assertRaises(ValueError):bind(self.ev,self.c,self.r[::2])
