"""Regression for original control/permission identity in actual paged contexts."""
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from rua_r05.paged_evidence import expand


class PagedRequestIdentity(unittest.TestCase):
    def receipt(self,execution,args,status='motion_completed'):
        return dict(role='tool',content=json.dumps(dict(execution=execution,status=status,
            physical_feedback=dict(stop=status,request=dict(name='gripper',args=args),
                accepted=dict(grip=-1),end_step=2,end_s=.1),
            body=dict(status='confirmed',steps=2,time=.1,eef=[0,0,.04],gap_m=.08,
                contact_checks={},locked=False))))

    def test_original_arguments_preserved_without_picking_a_preferred_mode(self):
        args=[dict(command='open',release_continuity='hand_or_table'),dict(command='open',drive_steps=12)]
        history=[self.receipt('old',dict(command='close')),dict(role='assistant'),dict(role='user')]
        history.extend(self.receipt('exec'+str(i),a) for i,a in enumerate(args))
        wire=dict(messages=[{}, {},dict(role='user',content='Historical directory only.\nrest')])
        s=SimpleNamespace(goal_history_start=1,active_task_event='task',event=lambda *a,**k:None)
        before=deepcopy((history,wire))
        with patch('r01_v2_count.count',return_value=10000):out=expand(s,wire,history)
        text=out['messages'][2]['content'];rows=json.loads(text.split('verdict. ',1)[1].split('\n',1)[0])
        self.assertEqual([r['original_request_arguments'] for r in rows],args)
        self.assertNotIn('"old"',text)
        self.assertEqual((history,wire),before)
        self.assertNotIn('supported_open',text)

    def test_unknown_records_keep_only_request_not_confirmed_effect(self):
        h=[self.receipt('unknown',dict(command='open',drive_steps=12),'unknown')]
        w=dict(messages=[{},{},dict(role='user',content='Historical directory only.')])
        s=SimpleNamespace(goal_history_start=0,event=lambda *a,**k:None)
        with patch('r01_v2_count.count',return_value=10000):out=expand(s,w,h)
        row=json.loads(out['messages'][2]['content'].split('verdict. ',1)[1])[0]
        self.assertEqual(row['original_request_arguments']['drive_steps'],12)
        self.assertNotIn('eef_world_m',row['historical_boundary_only'])
        with patch('r01_v2_count.count',return_value=32000):self.assertIs(expand(s,w,h),w)
