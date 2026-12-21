import unittest,json
from r04b_previews import PreviewSet

class PreviewTest(unittest.TestCase):
    def parse(self,*names,dup=False,extra=False,snap=True):
        c=dict(finish_reason='tool_calls',message=dict(tool_calls=[
            dict(id=str(i if not dup else 1),type='function',function=dict(name=n,
                arguments=json.dumps(dict(frame='world',xyz_m=[0,0,.1],yaw_world_rad=0)
                                     if n=='preview_move' else dict(x=1) if extra else {})))
            for i,n in enumerate(names)]))
        return PreviewSet.__new__(PreviewSet).parse_calls(c,dict(snapshot_id='s') if snap else None,spatial=True)

    def test_non_execution(self):
        for n in ['move','gripper','execute_plan','follow_plan','workspace','observe',
                  'inspect_plan','lower_until_support','maintain_pose','hand_relation']:
            for names in [('preview_move',n),(n,'preview_move')]:
                self.assertTrue(all(t=='invalid_batch' for _,t,_ in self.parse(*names)))
        self.assertRaises(ValueError,self.parse,'preview_move','preview_move',dup=True)
        for kwargs in [dict(extra=True),dict(snap=False)]:
            self.assertTrue(all(t=='invalid_batch' for _,t,_ in self.parse('hand_geometry','preview_move',**kwargs)))

    def test_independent(self):
        for names in [('preview_move','preview_move'),('hand_geometry','preview_move','read_body_state')]:
            self.assertEqual(tuple(n for _,n,_ in self.parse(*names)),names)
