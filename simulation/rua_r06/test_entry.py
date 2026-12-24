import unittest
from unittest.mock import patch
from rua_r06.__main__ import main
from rua_r06.read_pair import PlanReads


class Entry(unittest.TestCase):
    def test_explicit_launch(self):
        with patch('rua_r05.run.run') as run:
            main(['panda','--','--id','R06S002','--scene','R05W','--plan-images',
                  '--task-file','rua_r05/protocol/R05S003.txt'])
            self.assertIs(run.call_args.kwargs['plan_read_mixin'],PlanReads)
            self.assertTrue(run.call_args.args[0].plan_images)

    def test_openarm_untouched(self):
        with patch('rua_r06.__main__.inherited') as inherited:
            main(['openarm-placement','--','tag'])
            inherited.assert_called_once_with(['openarm-placement','--','tag'])
