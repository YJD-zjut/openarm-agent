import unittest,sys
from unittest.mock import patch
from rua_r06.body import main


class Routes(unittest.TestCase):
    def test_monitor(self):
        old=sys.argv
        def launch(module,run_name):
            self.assertEqual(module,'rua_r06m.autonomous')
            self.assertEqual(run_name,'__main__')
            self.assertEqual(sys.argv,[module,'dry','--vlm-port','23'])
            raise SystemExit(2)
        with patch('runpy.run_module',side_effect=launch),self.assertRaises(SystemExit):
            main(['openarm-space','--','dry','--vlm-port','23'])
        self.assertIs(old,sys.argv)

    def test_existing(self):
        for key in ['openarm-placement','panda']:
            with patch('rua_r06.body.existing') as run:
                main([key,'--','id'])
                run.assert_called_once_with([key,'--','id'])

    def test_explicit_continuation_preserves_arguments_and_argv(self):
        old=sys.argv
        args=['dry','--layout','pair','--task-file','first.txt',
              '--followup-task-file','next.txt']
        def launch(module,run_name):
            self.assertEqual(module,'rua_r06m.continuation')
            self.assertEqual(run_name,'__main__')
            self.assertEqual(sys.argv,[module,*args])
            return {'synthetic':True}
        with patch('runpy.run_module',side_effect=launch):
            self.assertEqual(main(['openarm-continuation','--',*args]),{'synthetic':True})
        self.assertIs(old,sys.argv)
