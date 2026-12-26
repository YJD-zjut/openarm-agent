"""Isolated protocol and tamper controls, no model, server, or dynamic simulation."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from backend import put
from rua_g.test_open import Client
from .continuation import Pair, Single
from .goal_windows import trace
from .two_world import SeparatedWorld
from .autonomous import PreviewRelocate
from rua_r05m.session_binding import fingerprint
from study import run


def answer(text='not sure', role='assistant', **fields):
    return dict(profile=Client.profile, capacity=100,
                usage=dict(prompt_tokens=10,completion_tokens=4,total_tokens=14),
                choices=[dict(finish_reason='stop',message=dict(role=role,content=text,**fields))])


def action():
    packet = answer(tool_calls=[dict(id='a', type='function',
        function=dict(name='execute_robot_action', arguments='{}'))])
    packet['choices'][0]['finish_reason']='tool_calls'
    return packet


class Tests(unittest.TestCase):
    def episode(self, replies, tasks=('next',), locked=False, result=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name)
        put(path/'config.json',{})
        put(path/'operations.json',[])
        e = Client('E05','place')
        e.operation = Mock(return_value=result or dict(status='ok'))
        s = SimpleNamespace(run=path,d=SimpleNamespace(time=1.),ops=[],locked=locked,close=Mock())
        e.sim_class=Mock(return_value=s)
        seen=[]
        it=iter(replies)
        def condition(data):
            seen.append(deepcopy(data))
            item=next(it)
            if isinstance(item, Exception):
                raise item
            return item
        run('protocol',model=condition,experiment=e,limit=None,followup_tasks=tasks)
        self.assertEqual(e.sim_class.call_count,1)
        s.close.assert_called_once()
        ev=json.loads((path/'events.json').read_bytes())
        return path, ev, seen, e.operation.call_count

    def test_legitimate_non_success_and_tasks_with_identical_text(self):
        path, ev, seen, n = self.episode([answer(),answer('unable'),action(),answer('end')],('next','next'))
        self.assertEqual(n,1)
        self.assertEqual(ev['termination'],'stop')
        self.assertEqual([a['goal'] for a in trace(path)['turns']],[0,1,2,2])
        self.assertNotIn('next', [m['content'] for m in seen[0]['messages']])
        self.assertEqual(seen[1]['messages'][-2]['content'],'not sure')
        self.assertEqual(seen[2]['messages'][-2]['content'],'unable')
        self.assertTrue(all(m['tools']==seen[0]['tools'] for m in seen))
        self.assertTrue(all('max_tokens' not in m for m in seen))

    def test_stopped_before_switch(self):
        for reply,why in [(answer('  '),'invalid_final'), (answer(role='user'),'invalid_final'),
                          (answer(tool_calls={}), 'invalid_final'),
                          (answer(function_call={'name':'execute_robot_action'}),'invalid_final'),
                          (TimeoutError(),'delivery_unknown'),
                          (dict(profile=Client.profile,error='context_limit'),'context_limit')]:
            path, ev, seen, n=self.episode([reply])
            self.assertEqual((ev['termination'],len(seen),n),(why,1,0))
            self.assertFalse(list(path.glob('*.followup.json')))

    def test_protection_and_unknown(self):
        for result,why in [(dict(status='in_flight'),'execution_unknown'),
                           (dict(execution_unknown=True),'execution_unknown'),
                           (dict(halted=True),'safety_stop')]:
            path, ev, seen, n=self.episode([action(),answer()],result=result)
            self.assertEqual((ev['termination'],len(seen),n),(why,1,1))
            self.assertNotIn('research_followups',ev)
        _,ev,seen,n=self.episode([answer()],locked=True)
        self.assertEqual((ev['termination'],len(seen),n),('safety_stop',1,0))

    def test_no_delivery_promotion_or_retry(self):
        path,ev,seen,n=self.episode([answer(),TimeoutError()])
        self.assertEqual((ev['termination'],len(seen),n),('delivery_unknown',2,0))
        self.assertEqual(trace(path)['input_goals'],2)
        self.assertFalse((path/'1.response.json').exists())

    def test_invalid_registration(self):
        for tasks in ('whole string',[None],[' '],[1]):
            with self.assertRaises(ValueError):
                run('never',followup_tasks=tasks)
        with self.assertRaises(ValueError):
            run('never', followup_tasks=['second'])

    def test_tamper(self):
        path, _, _, _ = self.episode([answer(),answer()])
        for name, edit in [
          ('0.followup.json',lambda x:x.update(operation_number=9)),
          ('0.response.json',lambda x:x.update(error='unknown')),
          ('0.request.json',lambda x:x['messages'].append(dict(role='user',content='next'))),
          ('1.request.json',lambda x:x['messages'][-2].update(content='altered')),
          ('1.request.json',lambda x:x['messages'][-1].update(content='substitution')),
          ('instructions.json',lambda x:x.update(run_id='other')),
          ('config.json',lambda x:x.update(extra=True))]:
            file=path/name
            original=file.read_bytes()
            data=json.loads(original)
            edit(data)
            put(file,data)
            with self.assertRaises(ValueError,msg=name):
                trace(path)
            file.write_bytes(original)
        self.assertEqual(len(trace(path)['boundaries']),1)

    def test_default(self):
        path, ev, seen, n=self.episode([answer()],())
        self.assertEqual((len(seen),n,ev['termination']),(1,0,'stop'))
        self.assertNotIn('research_followups',ev)
        self.assertFalse((path/'instructions.json').exists())

    def test_profile_retains_abilities(self):
        for baseline, candidate in [(PreviewRelocate,Single),(SeparatedWorld,Pair)]:
            reference=baseline(semantic_port=19152)
            profile=candidate(task='fresh goal',semantic_port=19152)
            original=reference.setup()
            cfg,api,text,budget=profile.setup()
            self.assertEqual((cfg,api,budget),(original[0],original[1],original[3]))
            self.assertEqual(text,'fresh goal')
            self.assertEqual(profile.digest,fingerprint(cfg))
            self.assertIs(profile.sim_class,reference.sim_class)
            self.assertEqual(profile.writes,reference.writes)
            self.assertEqual(profile.system,reference.system)
