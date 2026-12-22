import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from rua_r05m.guard_feedback import GuardFeedback,execution_state
from rua_r05m.evidence import EvidenceView
from plan import PADS


class Feedback(unittest.TestCase):
    def body(self):
        sim=SimpleNamespace(run=SimpleNamespace(name='isolated-run'),snap='captured',d=SimpleNamespace(time=7.5),ops=[{}],locked=False,
            planner=SimpleNamespace(allowed='private-owner',payload=(123,'private-pose'),support=True),
            touch=lambda:set(PADS),
            current=lambda sid:None)
        sim.get_robot_state=lambda:dict(run_id=sim.run.name,sim_time=sim.d.time,
            operation_number=len(sim.ops),joint_state=dict(position=[0.]),tcp_pose=dict(source='sim_encoder_FK'))
        return sim

    def test_registration_never_becomes_physical_or_global_authorization(self):
        sim=self.body();result=execution_state(sim)
        self.assertTrue(result['guard']['collision_payload_registered'])
        self.assertTrue(all(value is None for value in result['physical_effect'].values()))
        self.assertIsNone(result['dispatch_authorization'])
        self.assertNotIn('private',json.dumps(result))
        self.assertEqual(result['run_id'],'isolated-run');self.assertFalse(result['new_capture'])
        self.assertEqual((sim.d.time,len(sim.ops),sim.snap),(7.5,1,'captured'))

    def test_locked_and_stale_are_readable_without_clearing_them(self):
        sim=self.body();sim.locked=True
        def stale(sid):raise ValueError('stale_snapshot')
        sim.current=stale
        result=execution_state(sim)
        self.assertTrue(result['guard']['locked']);self.assertFalse(result['observation']['fresh'])
        self.assertTrue(sim.locked)

    def test_original_rejection_and_unknown_are_preserved(self):
        sim=self.body();original=dict(status='stopped',reason='placement_precondition',partial=True,
            halted=False,delivery='unknown',operation_number=1)
        with patch.object(EvidenceView,'call',return_value=original):
            result=GuardFeedback('ordinary').call(sim,'place_on_support',{},None)
        self.assertEqual({k:v for k,v in result.items() if k!='execution_guard_state'},original)
        self.assertNotIn('execution_guard_state',original)

    def test_actual_read_exception_gets_state_without_claiming_not_started(self):
        sim=self.body()
        with patch.object(EvidenceView,'call',side_effect=ValueError('stale snapshot')):
            result=GuardFeedback('ordinary').call(sim,'measure_grasp_axes',{},None)
        self.assertEqual(result['error'],'stale snapshot')
        self.assertIn('execution_guard_state',result)
        self.assertNotIn('dispatched',result);self.assertNotIn('status',result)
        self.assertEqual((sim.d.time,len(sim.ops)),(7.5,1))

    def test_write_exception_is_not_downgraded_to_observation_failure(self):
        policy=GuardFeedback('ordinary');sim=self.body()
        for name in policy.writes|{'unclassified_tool'}:
            with patch.object(EvidenceView,'call',side_effect=ValueError('partial state unknown')):
                with self.assertRaisesRegex(ValueError,'partial state unknown'):
                    policy.call(sim,name,{},None)

    def test_non_value_error_keeps_outer_handler(self):
        with patch.object(EvidenceView,'call',side_effect=RuntimeError('backend failed')):
            with self.assertRaises(RuntimeError):
                GuardFeedback('ordinary').call(self.body(),'measure_grasp_axes',{},None)

    def test_no_snapshot_is_not_claimed_fresh(self):
        sim=self.body();sim.snap=None
        self.assertIsNone(execution_state(sim)['observation']['fresh'])
        self.assertFalse(GuardFeedback('ordinary').call(sim,'execution_state',{'extra':1},None)['dispatched'])

    def test_native_placement_predicate_inputs_do_not_grant_permission(self):
        sim=self.body()
        self.assertTrue(execution_state(sim)['current_placement_gate']['native_precondition_conjunction'])
        for condition in ('no_snapshot','no_payload','no_pad_contact','no_binding'):
            sim=self.body()
            if condition=='no_snapshot':sim.snap=None
            elif condition=='no_payload':sim.planner.payload=None
            elif condition=='no_pad_contact':sim.touch=lambda:set()
            else:sim.planner.allowed=None
            result=execution_state(sim)
            self.assertFalse(result['current_placement_gate']['native_precondition_conjunction'])
            self.assertIsNone(result['dispatch_authorization'])
            self.assertIsNone(result['physical_effect']['carrying'])

    def test_mismatched_body_state_is_not_silently_joined(self):
        sim=self.body();original=sim.get_robot_state
        for mismatch in [dict(run_id='other'),dict(sim_time=8.),dict(operation_number=2)]:
            sim.get_robot_state=lambda:dict(original(),**mismatch)
            with self.assertRaisesRegex(ValueError,'identity mismatch'):
                execution_state(sim)

    def test_only_optional_tool_added_original_task_unchanged(self):
        old=EvidenceView('ordinary').setup();new=GuardFeedback('ordinary').setup()
        self.assertEqual(old[0],new[0]);self.assertEqual(old[2:],new[2:])
        self.assertEqual(old[1],new[1][:-1])

    def test_full_trial_variant_preserves_task_body_and_existing_tools(self):
        from rua_r05m.multi_task import MultiTask
        from rua_r05m.feedback_trial import FeedbackMultiTask
        old=MultiTask();new=FeedbackMultiTask()
        a=old.setup();b=new.setup()
        self.assertIs(old.sim_class,new.sim_class)
        self.assertEqual(old.system,new.system)
        self.assertEqual(a[0],b[0]);self.assertEqual(a[2:],b[2:])
        self.assertEqual(a[1],b[1][:-1])

    def test_query_not_hidden_by_operation_count_or_lock(self):
        policy=GuardFeedback('ordinary');api=policy.setup()[1]
        for count in (0,1,3):
            for locked in (False,True):
                sim=self.body();sim.ops=[{}]*count;sim.locked=locked
                exposed=policy.tools_for(sim,api)
                self.assertIn('execution_state',{t['function']['name'] for t in exposed})


if __name__=='__main__':unittest.main()
