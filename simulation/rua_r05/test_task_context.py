import json,unittest
from pathlib import Path
from copy import deepcopy
from rua_r05.task_context import retain_task

class CurrentTask(unittest.TestCase):
    def test_exact_original_task_retained_without_changing_history(self):
        wire=dict(messages=[dict(role='system',content='context'),
                            dict(role='user',content='old goal'),
                            dict(role='tool',tool_call_id='a',content='{"status":"read"}')])
        original=deepcopy(wire)
        task='Now pick up the yellow rectangular box.'
        result=retain_task(wire,task)
        self.assertEqual(wire,original)
        self.assertEqual(result['messages'][:-1],wire['messages'])
        self.assertEqual(result['messages'][-1],dict(role='user',content=task))
        self.assertIs(retain_task(result,task),result)

    @unittest.skipUnless(Path('runs/b58817852b914a299638ac575315bed3/25.wire').exists(),'original S003 raw archive not available')
    def test_actual_S003_wire_regression(self):
        p=Path('runs/b58817852b914a299638ac575315bed3')
        prior=json.loads((p/'23.wire').read_bytes())
        task=next(m['content'] for m in prior['messages']
                  if m['role']=='user' and isinstance(m.get('content'),str)
                  and m['content'].startswith('Now pick up the yellow'))
        for n in (24,25):
            wire=json.loads((p/f'{n}.wire').read_bytes())
            self.assertFalse(any(m.get('content')==task for m in wire['messages']))
            result=retain_task(wire,task)
            self.assertEqual(result['messages'][-1]['content'],task)

    def test_no_task_is_no_intervention(self):
        wire=dict(messages=[])
        self.assertIs(retain_task(wire,None),wire)

    def test_repeated_identical_task_is_a_distinct_current_event(self):
        task='Inspect the blue cube.'
        wire=dict(messages=[dict(role='user',content=task),
                            dict(role='assistant',content='Completed.')])
        first=retain_task(wire,task,'episode/1')
        second=retain_task(first,task,'episode/2')
        self.assertEqual(len(second['messages']),4)
        self.assertIn('"event_id": "episode/2"',second['messages'][-1]['content'])
        self.assertIn(task,second['messages'][-1]['content'])
        self.assertIs(retain_task(second,task,'episode/2'),second)
        self.assertEqual(wire['messages'][-1]['content'],'Completed.')

class Header(unittest.TestCase):
    def test_keep_new_goal_separate_from_tool_result(self):
        from rua_r05.task_context import project_goal
        w=dict(messages=[dict(role='system',content='scope'),
                         dict(role='user',content='Initial'),
                         dict(role='user',content='Historical directory only.'),
                         dict(role='assistant',tool_calls=[]),
                         dict(role='tool',content='last receipt')])
        old=deepcopy(w)
        x=project_goal(w,'Next','a/4')
        self.assertEqual(old,w)
        self.assertEqual(x['messages'][2:],w['messages'][2:])
        self.assertEqual(x['messages'][0],w['messages'][0])
        self.assertIn('Initial goal (history): Initial',x['messages'][1]['content'])
        self.assertIn('"task": "Next"',x['messages'][1]['content'])
        self.assertIs(x,project_goal(x,'Next','a/4'))
        self.assertIs(w,project_goal(w,None,None))
        self.assertNotEqual(project_goal(w,'Initial','a/1'),project_goal(w,'Initial','a/4'))
    def test_actual_s003_missing_task_legacy_page(self):
        from rua_r05.task_context import project_goal
        root=Path('runs/b58817852b914a299638ac575315bed3')
        if not root.is_dir():self.skipTest('S003 originals absent')
        prior=json.loads((root/'23.wire').read_bytes())
        task=next(m['content'] for m in prior['messages'] if m['role']=='user'
                  and isinstance(m['content'],str) and m['content'].startswith('Now pick up the yellow'))
        for n in [24,25]:
            w=json.loads((root/f'{n}.wire').read_bytes())
            x=project_goal(w,task,'test/23')
            self.assertIn(task,x['messages'][1]['content'])
            self.assertEqual(x['messages'][2:],w['messages'][2:])
