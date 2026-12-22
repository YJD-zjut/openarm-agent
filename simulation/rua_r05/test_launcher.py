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

    def test_optional_monitor_entries_select_without_import_or_dispatch(self):
        self.assertEqual(select(['openarm-semantic','R05M12','19040','19042']),
                         ('rua_r05m.semantic_trial',['R05M12','19040','19042']))
        self.assertEqual(select(['openarm-body','R05M13','19040','19042']),
                         ('rua_r05.openarm_body_trial',['R05M13','19040','19042']))
