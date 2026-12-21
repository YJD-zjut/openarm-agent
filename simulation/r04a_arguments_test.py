"""Actual archived failure regressions and synthetic zero-integration loop tests."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from backend import SCHEMA
from deploy.monitor.native_feedback import parse_for_feedback
from r04a_arguments import ArgumentFeedback, NotStarted, validate_call, reject


def parser(feedback=False):
    source = subprocess.check_output(['git', 'show', '07111e1:deploy/server/native21.py'])
    assert hashlib.sha256(source).hexdigest() == 'a7acc5c379a94d45cfd19d794d47aafebae2ab1b17d510d0c1d8caa2c75fc858'
    tree = ast.parse(source)
    scope = dict(json=json, re=re)
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('parse', 'parse_turn')]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), 'frozen-native-parser', 'exec'), scope)
    if feedback:
        old = scope['parse']
        scope['parse'] = lambda text, tools: parse_for_feedback(old, text, tools)
    return scope['parse_turn']


def archived_decode(row, feedback):
    # The actual final R04 service used end-of-turn + thinking.parse_answer,
    # not the older worker's stop-at-first-tool parse_turn entry.
    from rua_r04.thinking import parse, parse_answer
    native=SimpleNamespace(parse_turn=parser(feedback))
    raw=row['raw']
    assert row['stop']=='<|im_end|>' and raw.endswith(row['stop'])
    content=raw[:-len(row['stop'])]
    if '</think>' in content:
        return parse(content,row['stop'],row['tools'],native)
    return parse_answer(content,row['tools'],native)


class Archived(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {r['tag']:r for r in json.loads(Path('r04a_fixture.json').read_text())}

    def call(self, tag):
        row = self.rows[tag]
        msg = archived_decode(row, True)
        f = msg['tool_calls'][0]['function']
        return row, f['name'], json.loads(f['arguments'])

    def test_A09_conditional_missing_before_handler(self):
        row, name, args = self.call('A09')
        with self.assertRaises(NotStarted) as caught:
            validate_call(name, args, row['tools'], SCHEMA, 5)
        r = caught.exception.feedback
        self.assertFalse(r['dispatched'])
        self.assertEqual(r['status'], 'not_started')
        self.assertTrue(any('concrete_blockers' in v['message'] for v in r['issues']))
        args['assessment']['concrete_blockers'] = []  # Synthetic argument correction, not physical permission.
        validate_call(name, args, row['tools'], SCHEMA, 5)

    def test_A10_extra_retained_for_feedback(self):
        row = self.rows['A10']
        with self.assertRaises(KeyError):
            archived_decode(row, False)
        row, name, args = self.call('A10')
        self.assertEqual(name, 'check_motion')
        self.assertIn('contact_ref', args)
        with self.assertRaises(NotStarted) as caught:
            validate_call(name, args, row['tools'], SCHEMA)
        self.assertTrue(any(v['rule'] == 'additionalProperties' for v in caught.exception.feedback['issues']))

    def test_A13_identity_not_filled(self):
        row, name, args = self.call('A13')
        self.assertNotIn('after_operation', args)
        with self.assertRaises(NotStarted) as caught:
            validate_call(name, args, row['tools'], SCHEMA, 1)
        self.assertEqual(caught.exception.feedback['last_operation_number'], 1)
        self.assertNotIn('after_operation', args)
        owner = SimpleNamespace(writes={'execute_robot_action'})
        tools = ArgumentFeedback.tools_for(owner, SimpleNamespace(ops=[{}]), row['tools'])
        with self.assertRaises(NotStarted) as caught:
            validate_call(name, args, tools, SCHEMA, 1)
        self.assertEqual(caught.exception.feedback['last_operation_number'], 1)
        args['after_operation'] = 1
        validate_call(name, args, tools, SCHEMA, 1)
        # Bool is never a valid operation integer.
        args['after_operation'] = True
        with self.assertRaises(NotStarted):
            validate_call(name, args, tools, SCHEMA, 1)

    def test_actual_malformed_terminal_still_rejected(self):
        r = self.rows['A13-terminal']
        with self.assertRaises((ValueError, KeyError)):
            archived_decode(r, True)

    def test_role_and_multiple_call_boundaries_retained(self):
        row = self.rows['A09']
        for raw, stop in [(row['raw'] + row['raw'], row['stop']),
                          (row['raw'] + '<tool_response>', row['stop']),
                          (row['raw'], '<|im_start|>'),
                          (row['raw'].replace('execute_robot_action', 'not_offered'), row['stop'])]:
            with self.assertRaises((ValueError, KeyError)):
                parser(True)(raw, stop, row['tools'])

    def test_nonfinite_rejected_and_offered_inputs_not_mutated(self):
        row, name, args = self.call('A13')
        original = deepcopy(row['tools'])
        owner = SimpleNamespace(writes={'execute_robot_action'})
        tools = ArgumentFeedback.tools_for(owner, SimpleNamespace(ops=[]), original)
        self.assertEqual(original, row['tools'])
        args['translation_m'][0] = float('nan')
        with self.assertRaises(NotStarted):
            validate_call(name, args, tools, SCHEMA, 0)


class Loop(unittest.TestCase):
    def run_loop(self, requests, mode=None):
        from study import run
        fixture = json.loads(Path('r04a_fixture.json').read_text())[0]
        with tempfile.TemporaryDirectory() as tmp:
            class Sim:
                def __init__(self, cfg):
                    self.run=Path(tmp); self.d=SimpleNamespace(time=0.)
                    self.ops=[]; self.locked=False
                def close(self): pass
            class Policy(ArgumentFeedback):
                open_cognition=True
                profile='synthetic-offline-only'
                writes={'execute_robot_action'}
                sim_class=Sim
                def setup(self): return {}, deepcopy(fixture['tools']), 'Synthetic interface test, not autonomy evidence.', None
                def begin(self, sim, hist, events): self.sim=sim; return hist
                def failure(self, response): return None
                def unknown(self, result): return result.get('execution_unknown', False)
                def call(self, sim, name, args, events):
                    sim.ops.append(deepcopy(args)); sim.d.time += .01
                    if mode == 'unknown': raise RuntimeError('after handler entry')
                    if mode == 'typed_after_entry': reject('not actually preflight')
                    return dict(status='complete', operation_number=len(sim.ops))
            policy = Policy()
            queue=iter(requests)
            def model(wire):
                i, args = next(queue)
                calls=[] if args is None else [dict(id=f'test-{i}',type='function',
                    function=dict(name='execute_robot_action',arguments=json.dumps(args)))]
                return dict(choices=[dict(message=dict(role='assistant',content='',tool_calls=calls),
                                          finish_reason='tool_calls' if calls else 'stop')])
            folder=run('r04a-zero-step', model=model, limit=None, experiment=policy)
            return json.loads((folder/'events.json').read_bytes()), deepcopy(policy.sim.ops)

    @staticmethod
    def args():
        return dict(arm='right',action='move_relative',frame='base',translation_m=[.001,0,0],
                    rotation_vector_rad=[0,0,0],assessment=dict(holding_state='empty',reason='synthetic'))

    def test_zero_dispatch_feedback_then_new_valid_request(self):
        bad=self.args(); bad.pop('frame')
        good=self.args()
        missing_identity=self.args()
        corrected=dict(self.args(),after_operation=1)
        e,ops=self.run_loop(list(enumerate([bad,good,missing_identity,corrected,None])))
        self.assertEqual(len(ops), 2)
        self.assertEqual([c['result'].get('status') for c in e['calls']],
                         ['not_started','complete','not_started','complete'])
        self.assertEqual(e['termination'],'stop')
        self.assertNotIn('after_operation',ops[0])
        self.assertEqual(ops[1]['after_operation'],1)

    def test_real_or_typed_post_entry_unknown_never_retried(self):
        for mode in ['unknown','typed_after_entry']:
            e,ops=self.run_loop([(0,self.args()),(1,None)], mode)
            self.assertEqual(len(ops),1)
            self.assertEqual(len(e['requests']),1)
            self.assertEqual(e['termination'],'execution_unknown')
            self.assertTrue(e['calls'][0]['result']['execution_unknown'])


if __name__ == '__main__': unittest.main()
