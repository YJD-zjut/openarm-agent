"""Received H11 feedback semantics; no integration, rendering or generation."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from rua_r05m.guard_feedback import GuardFeedback
from rua_r05m.evidence import EvidenceView


class PlanningFailureScope(unittest.TestCase):
    def sim(self):
        return SimpleNamespace(run=SimpleNamespace(name='isolated'),
            d=SimpleNamespace(time=2.),ops=[],locked=True,snap='old',
            planner=SimpleNamespace(payload=None,support=False))

    def test_local_failures_keep_original_error_without_global_verdict(self):
        cases=[('ik_unreachable','local_ik_search',False),
               ('planned collision','model_path_collision_check',True),
               ('unclassified original failure','unclassified_query_rejection',None)]
        for error,stage,checked in cases:
            with self.subTest(error=error):
                sim=self.sim()
                with patch.object(EvidenceView,'call',side_effect=ValueError(error)),\
                     patch('rua_r05m.guard_feedback.execution_state',side_effect=AssertionError('unneeded body read')):
                    got=GuardFeedback('ordinary').call(sim,'check_motion',{},None)
                self.assertEqual(got['error'],error)
                scope=got['query_failure_scope']
                self.assertEqual(scope['stage'],stage)
                self.assertIs(scope['collision_path_checked'],checked)
                self.assertIsNone(scope['global_physical_feasibility'])
                self.assertIsNone(scope['dispatch_authorization'])
                self.assertIsNone(got['collision_scope']['physical_carrying'])
                self.assertEqual((sim.d.time,sim.ops,sim.locked,sim.snap),(2.,[],True,'old'))

    def test_success_is_unchanged_and_original_dict_is_not_mutated(self):
        original=dict(feasible=True,executed=False,goal_tcp=[[1]])
        with patch.object(EvidenceView,'call',return_value=original):
            got=GuardFeedback('ordinary').call(self.sim(),'check_motion',{},None)
        self.assertEqual({k:v for k,v in got.items() if k!='collision_scope'},original)
        self.assertNotIn('collision_scope',original)

    def test_error_length_and_unclassified_exceptions_keep_original_boundaries(self):
        error='x'*300
        with patch.object(EvidenceView,'call',side_effect=ValueError(error)):
            got=GuardFeedback('ordinary').call(self.sim(),'check_motion',{},None)
        self.assertEqual(got['error'],error[:220])
        for name in GuardFeedback('ordinary').writes|{'unclassified_tool'}:
            with patch.object(EvidenceView,'call',side_effect=ValueError('partial execution unknown')):
                with self.assertRaisesRegex(ValueError,'partial execution unknown'):
                    GuardFeedback('ordinary').call(self.sim(),name,{},None)
        with patch.object(EvidenceView,'call',side_effect=RuntimeError('unknown backend error')):
            with self.assertRaises(RuntimeError):
                GuardFeedback('ordinary').call(self.sim(),'check_motion',{},None)
