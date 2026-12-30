from unittest import TestCase
from unittest.mock import patch
from rua_r06.test_latest import Session

class Pair(TestCase):
    def test_hand_off(self):
        for case in ['pair','single','missing_first','unknown','explicit','program','disabled','changed']:
            with self.subTest(case=case):
                s=Session()
                s.window_pair=case!='disabled'
                s.program_frames=['explicit'] if case=='program' else []
                def change(agent):
                    if case=='unknown':agent.unknown=True
                    if case=='explicit':agent.extra='manual'
                    if case=='changed':agent.active_task_event='new'
                s.change=change
                def frame(root,start,w,serial):
                    w.first_image='first'
                    steps=[10] if case in ('single','missing_first') else [5,10]
                    return 'last',[dict(step=i,capture_ns=w.started_ns+i) for i in steps],([5,10] if case=='missing_first' else steps)
                with patch('rua_r06.latest.prepare',side_effect=frame):
                    s.actor('call','move',{})
                self.assertEqual(s.calls,1)
                self.assertEqual(s.program_frames,{'pair':['first'],'program':['explicit']}.get(case,[]))
                self.assertEqual(s.extra,{'unknown':None,'changed':None,'explicit':'manual'}.get(case,'last'))
                self.assertEqual(s.row[1].get('first_projected',False),case=='pair')
