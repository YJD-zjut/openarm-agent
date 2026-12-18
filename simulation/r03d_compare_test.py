import unittest,json,copy
from pathlib import Path
from r03d_compare import Compare,Remember

class BatchTest(unittest.TestCase):
    def test_archive(self):
        c=json.loads(Path('r03c_data/D19/14.response').read_bytes())['choices'][0]
        s=object.__new__(Compare)
        def names(choice):return [k for i,k,a in s.parse_calls(choice,None,spatial=True)]
        bad=['invalid_batch']*2
        self.assertEqual([k for i,k,a in Remember.parse_calls(s,c,None,spatial=True)],bad)
        self.assertEqual(names(c),['preview_move','hand_geometry'])
        for op in ('gripper','move','observe','lower_until_support','execute_plan','workspace','preview_move'):
            q=copy.deepcopy(c)
            f,g=q['message']['tool_calls']
            g['function']['name']=op
            self.assertEqual(names(q),['preview_move']*2 if op=='preview_move' else bad)
        g['id']=f['id']
        with self.assertRaises(ValueError):names(q)
