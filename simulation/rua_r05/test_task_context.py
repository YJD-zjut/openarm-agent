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
