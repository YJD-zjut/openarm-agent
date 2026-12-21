from types import SimpleNamespace
from unittest import TestCase
from rua_r04a.free import Study,Service

class Free(TestCase):
    def test_same_inputs(self):
        a=Study('change')
        cfg,tools,prompt,budget=a.setup()
        for mode in ('constant','other'):
            b=Study(mode)
            self.assertEqual((cfg,tools,prompt,budget,a.system),(*b.setup(),b.system))
        self.assertIsNone(budget)
        self.assertNotIn('变色',Study('ordinary').setup()[2])
        for n in (0,1):
            spec={t['function']['name']:t['function']['parameters'] for t in a.tools_for(SimpleNamespace(ops=[None]*n),tools)}
            self.assertIn('read_recorded_region',spec)
            self.assertEqual('after_operation' in spec['execute_robot_action']['required'],bool(n))
            self.assertEqual(spec['check_motion']['properties']['action']['enum'],['move_relative'])
            self.assertIn('plan_center',spec)
            self.assertIn('execute_pose',spec)
    def test_nonfeedback_endpoint(self):
        from unittest.mock import patch
        with patch('rua_g2.service.Native.request',return_value={'worker':{}}) as mock:
            r=Service(262144)(dict(profile='openarm-g-native',model='qwen4'))
            self.assertEqual(r['delivery'],'not_sent')
            self.assertEqual(mock.call_count,1)
