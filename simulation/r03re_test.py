import unittest,json,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from r03re_window import bind,command_allowed,check_worker,FLAG,receipt
from r03re_probe import Uncapped,OpenTrial,config
from r01_a11_guard import precheck
from r01_a11 import Local
from r01_session import Session

MOVE=dict(xyz=[0,0,0],quat=[1,0,0,0])
class Limits(unittest.TestCase):
    def test_boundaries(self):
        for cmd,last in [(MOVE,316),({'grip':1},358),(dict(MOVE,hold_steps=1),369),({'maintain':5},370)]:
            self.assertTrue(command_allowed(cmd,last,False))
            self.assertFalse(command_allowed(cmd,last+1,False))
            self.assertTrue(command_allowed(cmd,1001,True))
    def test_shape(self):
        for n in (0,False,55,1.0):
            with self.assertRaises(ValueError):command_allowed(dict(MOVE,hold_steps=n),0,True)
        with self.assertRaises(ValueError):command_allowed({'macro':True},317,True)
    def test_contact(self):
        f=dict(empty=False,supported=False,opposed_recent=False)
        for cmd in (MOVE,dict(grip=-1)):
            with self.assertRaises(ValueError):precheck(f,cmd)
    def test_binding(self):
        for k in ('E02','E05'):
            cfg=config(k,paced=True)
            args=(k,True,True,0,True,375,True,False,False)
            bind(cfg,*args)
            with self.assertRaises(ValueError):bind(dict(cfg,initial=1),*args)
    def test_first_capture(self):
        with tempfile.TemporaryDirectory() as d,patch.object(Session,'__init__',return_value=None) as init:
            arm=SimpleNamespace(run=Path(d),worker_flags=(FLAG,),isolated_r01=True,window46=True)
            path=arm.run/'re_window.json'
            env=SimpleNamespace(env=SimpleNamespace(horizon=1000,control_freq=20,ignore_done=True))
            with self.assertRaises(RuntimeError):receipt(env,False)
            path.write_text(json.dumps(receipt(env,True)))
            for cls,n in [(Uncapped,None),(OpenTrial,370)]:
                x=cls.__new__(cls)
                Local.__init__(x,arm,'S5')
                self.assertEqual((x.actor_limit,init.call_args.args[-1]),(n,n))
            path.write_text('{}')
            with self.assertRaises(ValueError):check_worker(arm)
            arm.worker_flags=('--fs-load-375',)
            with self.assertRaises(ValueError):check_worker(arm)
