import unittest
import numpy as np
from servo13 import Servo
from rua_r05.direction import directed_translation


class Direction(unittest.TestCase):
    def test_baseline_limit(self):
        servo=Servo({})
        for delta in (np.zeros(3),np.array([.001,-.0005,0]),np.array([.22,.14,-.14]),
                      *np.random.default_rng(109).uniform(-.4,.4,(100,3))):
            old=servo.propose(delta)[1]
            v=directed_translation(delta,old)
            self.assertTrue(np.all(abs(v)<=abs(old)))
            np.testing.assert_allclose(np.cross(v,delta),0,atol=1e-15)
            self.assertEqual(max(abs(v)),max(abs(old)))
            if max(abs(delta))<.01:
                np.testing.assert_allclose(v,old,atol=1e-15)

    def test_invalid(self):
        for d in ([1,2],[-1,2,3],[1,2,np.nan]):
            with self.assertRaises(ValueError):
                directed_translation(d,[1,1,1])

    def test_worker_binding(self):
        import json,tempfile
        from types import SimpleNamespace
        from pathlib import Path
        from r03re_window import DIRECTED,SENSOR,check_worker
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            worker=SimpleNamespace(run=root,isolated_r01=True,window46=True)
            for flag in (DIRECTED,SENSOR):
                worker.worker_flags=(flag,)
                for enabled in (True,False):
                    (root/'re_window.json').write_text(json.dumps(dict(sensor_period_steps=5,
                        open_steps=True,ignore_done=True,directed_empty=enabled)))
                    if enabled==(flag==DIRECTED):
                        check_worker(worker)
                    else:
                        with self.assertRaises(ValueError):check_worker(worker)

    def test_entry(self):
        from rua_r05.run import arguments
        args=['--id','R05S019','--scene','R04G','--task-file',__file__]
        self.assertFalse(arguments(args+['--duplex']).directed_empty)
        with self.assertRaises(SystemExit):
            arguments(args+['--directed-empty'])
        for flag in ('--duplex','--sensor-stream'):
            self.assertTrue(arguments(args+[flag,'--directed-empty']).directed_empty)
