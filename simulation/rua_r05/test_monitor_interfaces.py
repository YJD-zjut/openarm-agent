"""Regression of received interface metadata; no body or inference dispatch."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from r04a_arguments import ArgumentFeedback
from rua_r05m.guard_feedback import GuardFeedback, planning_scope
from rua_r05m.evidence import EvidenceView
from unittest.mock import patch


class MonitorInterfaces(unittest.TestCase):
    def test_operation_annotation_does_not_pollute_aliased_pixel_schema(self):
        leaf = dict(type='integer', minimum=0)
        tools = [dict(function=dict(name='write', parameters=dict(
            type='object', properties=dict(after_operation=leaf,
                pixel=dict(type='array',items=leaf)), required=[])))]
        old = deepcopy(tools)
        policy = ArgumentFeedback(); policy.writes = {'write'}
        got = policy.tools_for(SimpleNamespace(ops=[None]), tools)
        props = got[0]['function']['parameters']['properties']
        self.assertEqual(props['pixel']['items'], leaf)
        self.assertIn('description', props['after_operation'])
        self.assertIsNot(props['pixel']['items'], props['after_operation'])
        self.assertEqual(tools, old)
        self.assertIn('after_operation',got[0]['function']['parameters']['required'])

    def test_planning_registration_is_not_physical_carrying_or_permission(self):
        for payload in (None, ('private-id', 'private-transform')):
            for support in (False, True):
                sim=SimpleNamespace(run=SimpleNamespace(name='run'),d=SimpleNamespace(time=1.5),
                    ops=[None],planner=SimpleNamespace(payload=payload,support=support))
                x=planning_scope(sim)
                self.assertEqual(x['rigid_registered_payload_included'],payload is not None)
                self.assertEqual(x['support_contact_mode'],support)
                self.assertIsNone(x['physical_carrying'])
                self.assertIsNone(x['dispatch_authorization'])
                self.assertNotIn('private-id',str(x))

    def test_original_check_result_fields_are_not_replaced(self):
        sim=SimpleNamespace(run=SimpleNamespace(name='r'),d=SimpleNamespace(time=2),ops=[],
                            planner=SimpleNamespace(payload=None,support=False))
        original=dict(path=['native'],result='not evidence of physical outcome')
        with patch.object(EvidenceView,'call',return_value=original):
            result=GuardFeedback('ordinary').call(sim,'check_motion',{},None)
        self.assertEqual({k:v for k,v in result.items() if k!='collision_scope'},original)
        self.assertNotIn('collision_scope',original)
