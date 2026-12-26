from unittest.mock import patch
import unittest
from rua_r06.__main__ import main


class Profile(unittest.TestCase):
    def test_signal(self):
        args=['panda','--','--id','R06S003','--scene','R05W','--duplex','--plan-images',
              '--directed-empty','--task-file','rua_r06/signal_task.txt']
        with patch('rua_r05.run.run') as launch:
            main([*args,'--signal','cue','--review-mode','live'])
            self.assertTrue(launch.call_args.args[0].sensor_stream)
            self.assertEqual(launch.call_args.kwargs['signal'],'cue')
            self.assertEqual(launch.call_args.kwargs['review_mode'],'live')
