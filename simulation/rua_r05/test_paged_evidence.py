import json, unittest
from types import SimpleNamespace
from unittest.mock import patch
from rua_r05.paged_evidence import append,expand


def history(i):
    return dict(role='tool',content=json.dumps(dict(execution='ex'+str(i),
        status='motion_completed',physical_feedback=dict(stop='motion_completed',
        request=dict(name='move'),accepted={},end_step=i,end_s=float(i)),body=dict(status='confirmed',
        steps=i,time=float(i),eef=[0.,0.,float(i)],gap_m=.05,
        contact_checks=dict(empty=False),locked=False))))


class Paged(unittest.TestCase):
    def test_current_goal_only_without_evaluation_or_world_access(self):
        from copy import deepcopy
        h=[history(1),history(2)]
        w=dict(messages=[dict(role='system'),dict(role='user'),
            dict(role='user',content='Historical directory only.\nexisting point sheet')])
        frozen=deepcopy((h,w))
        s=SimpleNamespace(goal_history_start=1,active_task_event='goal2',event=lambda *a,**k:None)
        with patch('r01_v2_count.count',return_value=10000):
            out=expand(s,w,h)
        text=out['messages'][2]['content']
        self.assertIn('ex2',text)
        self.assertNotIn('ex1',text)
        self.assertIn('historical_boundary_only',text)
        self.assertTrue(text.endswith('existing point sheet'))
        self.assertEqual((h,w),frozen)
        self.assertEqual(out['messages'][:2],w['messages'][:2])
        with patch('r01_v2_count.count',return_value=30000):
            self.assertIs(expand(s,w,h),w)
        self.assertIs(append(w,[]),w)
        with self.assertRaises(ValueError):
            expand(SimpleNamespace(goal_history_start=3),w,h)

    def test_plain_context_and_unknown_cannot_become_live_body(self):
        w=dict(messages=[{},{},dict(role='user',content='Historical references record. []')])
        self.assertIs(append(w,[history(1)]),w)
        w['messages'][2]['content']='Historical directory only.'
        r=json.loads(history(1)['content'])
        r['status']=r['physical_feedback']['stop']='unknown'
        out=append(w,[dict(role='tool',content=json.dumps(r))])
        projection=json.loads(out['messages'][2]['content'].split('verdict. ')[1])
        self.assertEqual(projection[0]['historical_boundary_only'],dict(stop='unknown',action='move'))


class Handoff(unittest.TestCase):
    def setUp(self):
        from rua_r05.workspace import Session
        from rua_r05.task_context import project_goal
        self.s=object.__new__(Session)
        self.s.log=SimpleNamespace(emit=lambda kind,**kw:'event/2')
        self.s.history=[dict(role='system',content='base'),dict(role='user',content='Same'),history(1)]
        self.s.event('research_followup',after_turn=2,task='Same',state_id='sample')
        self.s.history.extend([dict(role='assistant',content='prior'),dict(role='user',content='Same'),
                               dict(role='assistant',content='next'),history(2)])
        self.w=project_goal(dict(messages=[*self.s.history[:2],
            dict(role='user',content='Historical references (not active instructions). record. [{"index":2}]\n{"rows":[]}'),
            *self.s.history[-2:]]),'Same','event/2')

    def test_repeated_goal_is_indexed_once_with_actual_event(self):
        from copy import deepcopy
        before=deepcopy(self.w)
        with patch('r01_v2_count.count',return_value=10000):
            out=expand(self.s,self.w,self.s.history)
            self.assertIs(expand(self.s,out,self.s.history),out)
        self.assertEqual(self.w,before)
        lines=out['messages'][2]['content'].splitlines()
        self.assertIn('index 4.',lines[1])
        self.assertEqual(lines[0],before['messages'][2]['content'].splitlines()[0])
        self.assertEqual(lines[-1],'{"rows":[]}')
        self.assertEqual(out['messages'][3:],before['messages'][3:])

    def test_no_guessed_boundary_or_displaced_context(self):
        with patch('r01_v2_count.count',return_value=32000):
            self.assertIs(expand(self.s,self.w,self.s.history),self.w)
        with patch('r01_v2_count.count',side_effect=AssertionError('unexpected projection')):
            self.assertIs(expand(self.s,self.w,self.s.history[:5]),self.w)
            self.s.active_task_event='event/other'
            self.assertIs(expand(self.s,self.w,self.s.history),self.w)
            self.s.active_task_event='event/2'
            self.s.history[4]['content']='Other'
            self.assertIs(expand(self.s,self.w,self.s.history),self.w)
