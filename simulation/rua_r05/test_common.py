"""Common gateway to actual experiment setup. Never invoke model or body."""
import sys
import unittest
from unittest.mock import patch
from rua_r05.__main__ import main
from rua_r05m.client import MonitoredService
from importlib import import_module
from rua_r05m.evidence import EvidenceView


class Common(unittest.TestCase):
    def test_monitor_real_setup_without_service_or_physics(self):
        cases=[('openarm',['trial','change','19000'],lambda:EvidenceView('change')),
               ('openarm-layout',['trial','19000','R05N02'],lambda:import_module('rua_r05m.new_task').NewTask('R05N02')),
               ('openarm-multi',['trial','19000'],lambda:import_module('rua_r05m.multi_task').MultiTask())]
        for backend,args,reference in cases:
            with self.subTest(backend=backend),patch('study.run',return_value=None) as entry, \
                    patch.object(MonitoredService,'request',side_effect=AssertionError('network')):
                before=sys.argv
                main([backend,*args])
                original=reference()
                self.assertIs(sys.argv,before)
                entry.assert_called_once()
                self.assertEqual(entry.call_args.args,('trial',))
                kw=entry.call_args.kwargs
                self.assertIsNone(kw['limit'])
                self.assertEqual(kw['model'].port,19000)
                self.assertEqual(kw['model'].run_id,'trial')
                self.assertFalse(kw['model'].thinking)
                actual=kw['experiment']
                self.assertEqual(type(actual).__name__,type(original).__name__)
                self.assertIsInstance(actual,EvidenceView)
                self.assertIs(actual.sim_class,original.sim_class)
                self.assertEqual(actual.setup(),original.setup())
                cfg,api,prompt,budget=actual.setup()
                self.assertIsNone(budget)
                self.assertTrue(prompt)
                names={x['function']['name'] for x in api}
                self.assertTrue({'embodied_evidence','observation_window','get_robot_snapshot'}<=names)

    def test_invalid_profile_restores_cli(self):
        old=sys.argv
        with patch('study.run') as run,self.assertRaises(ValueError):
            main(['openarm','trial','otherworld','19000'])
        run.assert_not_called()
        self.assertIs(sys.argv,old)
