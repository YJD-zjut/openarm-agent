import unittest
from rua_r05.closure_status import inspect


class Closure(unittest.TestCase):
    def test_cleanup_after_tool_crash_is_incomplete(self):
        events=[dict(kind='answer'),dict(kind='research_followup'),
                dict(kind='g2_intent',id='x/3',cid='c',tool='closure_history'),
                dict(kind='end',locked=False,unknown=False)]
        r=inspect(events)
        self.assertFalse(r['interaction_complete'])
        self.assertEqual(r['pending_native_calls'][0]['tool'],'closure_history')
        self.assertIsNone(r['process_exit'])
        events.insert(-1,dict(kind='g2_result',cid='c'))
        events.insert(-1,dict(kind='answer'))
        self.assertTrue(inspect(events)['interaction_complete'])
        self.assertIsNone(inspect(events)['task_success'])

    def test_unknown_is_not_cleared_by_answer(self):
        r=inspect([dict(kind='answer'),dict(kind='end',locked=True,unknown=True)])
        self.assertTrue(r['interaction_complete'])
        self.assertTrue(r['unknown'])

    def test_monitor_late_result_cannot_retroactively_support_answer(self):
        # Monitor independently reported this ordering at I01-P14.
        events=[dict(kind='current_user_task',id='task'),
                dict(kind='g2_intent',cid='c',id='intent',tool='move'),
                dict(kind='answer',id='answer'),
                dict(kind='g2_result',cid='c',id='late-result'),
                dict(kind='end',locked=False,unknown=False)]
        r=inspect(events)
        self.assertFalse(r['pending_native_calls'])
        self.assertTrue(r['answer_after_last_native_call'])
        self.assertFalse(r['answer_after_last_native_result'])
        self.assertFalse(r['interaction_complete'])
        events.insert(-1,dict(kind='answer',id='second-answer'))
        self.assertTrue(inspect(events)['interaction_complete'])
        self.assertIsNone(inspect(events)['task_success'])

    def test_no_tool_answer_and_new_unanswered_task(self):
        events=[dict(kind='current_user_task'),dict(kind='answer'),
                dict(kind='end',locked=False,unknown=False)]
        self.assertTrue(inspect(events)['answer_after_last_native_result'])
        events.insert(-1,dict(kind='research_followup'))
        self.assertFalse(inspect(events)['interaction_complete'])
