"""Unified launcher selects existing simulation entries without hidden startup."""
import sys, unittest
from unittest.mock import patch
from rua_r05.__main__ import select, main, BACKENDS


class SharedEntries(unittest.TestCase):
    def test_original_routes_retained(self):
        original={'panda':'rua_r05.run','panda-signal':'rua_r05.signal_trial',
            'panda-watch':'rua_r05.matched_watch','openarm':'rua_r05m.openarm_trial',
            'openarm-layout':'rua_r05m.new_task','openarm-multi':'rua_r05m.multi_task',
            'openarm-semantic':'rua_r05m.semantic_trial','openarm-body':'rua_r05.openarm_body_trial'}
        self.assertEqual({k:BACKENDS[k] for k in original},original)

    def test_new_routes_pass_original_backend_arguments_without_interpretation(self):
        for name,module in [('openarm-views','rua_r05m.views_trial'),
                            ('openarm-simple','rua_r05m.simple_framework')]:
            args=['NEW_ID','--vlm-port','19149','--semantic-port','19150',
                  '--deployment-file','site.json','--request-journal','new-journal']
            self.assertEqual(select([name,'--',*args]),(module,args))
            before=sys.argv
            def execute(actual,run_name):
                self.assertEqual(actual,module);self.assertEqual(run_name,'__main__')
                self.assertEqual(sys.argv,[module,*args])
            with patch('rua_r05.__main__.runpy.run_module',side_effect=execute) as run:
                main([name,'--',*args]);run.assert_called_once()
            self.assertIs(sys.argv,before)

    def test_backend_error_does_not_change_global_arguments_or_retry(self):
        before=sys.argv
        with patch('rua_r05.__main__.runpy.run_module',side_effect=ValueError('original error')) as run:
            with self.assertRaisesRegex(ValueError,'original error'):
                main(['openarm-simple','--','--help'])
            run.assert_called_once()
        self.assertIs(sys.argv,before)
