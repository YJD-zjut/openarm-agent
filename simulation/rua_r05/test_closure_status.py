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
