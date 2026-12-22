import unittest
from unittest.mock import patch
import sys
from rua_r05.__main__ import select,main

class Launch(unittest.TestCase):
    def test_body_specific_arguments_preserved(self):
        self.assertEqual(select(['panda','--','--id','R05S010','--task-file','goal.txt']),
                         ('rua_r05.run',['--id','R05S010','--task-file','goal.txt']))
        self.assertEqual(select(['openarm','R05M01','constant','19040']),
                         ('rua_r05m.openarm_trial',['R05M01','constant','19040']))
    def test_dispatch_uses_existing_backend_without_rewriting_arguments(self):
        original=sys.argv
        seen=[]
        def run(module,run_name):
            seen.append((module,run_name,list(sys.argv)))
        with patch('runpy.run_module',run):
            main(['panda','--','--id','R05S010'])
        self.assertIs(sys.argv,original)
        self.assertEqual(seen,[('rua_r05.run','__main__',['rua_r05.run','--id','R05S010'])])
