"""Zero-integration entry validation. No service or model is invoked."""
import tempfile
from pathlib import Path
import unittest
from rua_r05.run import arguments
from r04b_tasks import Tasks
from r04b_session import Session
from rua_r05.workspace import Session as Integrated
from r04b_previews import PreviewSet

class Entry(unittest.TestCase):
    def test_task_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'task.txt'
            p.write_text('Move the blue cube, then inspect the result.')
            a = arguments(['--id','R05S001','--scene','R04E','--task-file',str(p)])
            self.assertEqual(a.task, p.read_text())
            self.assertTrue(issubclass(Tasks, Session))
    def test_attempt_identity_cannot_escape(self):
        with self.assertRaises(SystemExit):
            arguments(['--id','../old','--scene','R04E','--task-file','unused'])


class ExistingCapabilities(unittest.TestCase):
    def test_previews_and_pose_feedback_are_in_runtime_chain(self):
        from r04b_pose_feedback import PoseFeedback
        import json
        self.assertTrue(issubclass(Integrated,PreviewSet))
        self.assertTrue(issubclass(Integrated,PoseFeedback))
        packet=dict(finish_reason='tool_calls',message=dict(tool_calls=[
            dict(id=str(i),type='function',function=dict(name='preview_move',
                arguments=json.dumps(dict(frame='world',xyz_m=[0,0,.1],yaw_world_rad=0))))
            for i in range(2)]))
        s=object.__new__(Integrated)
        r=s.parse_calls(packet,dict(snapshot_id='s'),spatial=True)
        self.assertEqual([n for _,n,_ in r],['preview_move','preview_move'])


class Followups(unittest.TestCase):
    def test_task_boundary_preserves_separate_user_intents(self):
        with tempfile.TemporaryDirectory() as d:
            first=Path(d)/'first';first.write_text('Inspect the blue cube.')
            second=Path(d)/'second';second.write_text('Now inspect the yellow box.')
            a=arguments(['--id','R05S003','--scene','R04E','--task-file',str(first),
                         '--followup-task-file',str(second)])
            self.assertEqual(a.task,'Inspect the blue cube.')
            self.assertEqual(a.followups,['Now inspect the yellow box.'])
