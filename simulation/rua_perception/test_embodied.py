import unittest
from types import SimpleNamespace
from unittest.mock import patch
from rua_perception.embodied import Feedback, Episode, touch_summary


class FeedbackTest(unittest.TestCase):
    def test_no_false_nonexecution(self):
        trial=Feedback('S09')
        sim=SimpleNamespace(ops=[{}],d=SimpleNamespace(time=.3))
        with patch.object(Episode,'call',side_effect=ValueError('operation_identity')) as call:
            row=trial.call(sim,'execute_robot_action',{},None)
            self.assertIs(row['dispatched'],False)
            self.assertEqual(row['last_operation_number'],1)
            self.assertIsNone(row['supplied_after_operation'])
            self.assertEqual(call.call_count,1)
        def partial(*args):
            sim.ops.append({})
            raise ValueError('operation_identity')
        for error in [partial,ValueError('unexpected')]:
            with patch.object(Episode,'call',side_effect=error):
                with self.assertRaises(ValueError):
                    trial.call(sim,'execute_robot_action',{},None)

    def test_contacts_exclude_object_labels(self):
        x=touch_summary([('block7','openarm_right_left_finger_collision'),('front_table','block7')])
        self.assertEqual(x,dict(left=True,right=False))

    def test_base_delta_both_signs(self):
        from rua_perception.embodied import base_effect
        import numpy as np
        start=np.eye(4);start[2,3]=.45
        end=start.copy();end[2,3]=.4
        self.assertAlmostEqual(base_effect(start,end)['delta_z'],-.05)
        self.assertAlmostEqual(base_effect(end,start)['delta_z'],.05)
