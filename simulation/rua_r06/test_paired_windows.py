import unittest
from pathlib import Path
from rua_r06.paired_windows import bind


class Bind(unittest.TestCase):
    def test_prompt_not_position(self):
        p=Path(__file__).parents[1]/'rua_r05/protocol'
        a,b=[dict(task=(p/f'R05S00{i}.txt').read_text().strip()) for i in (3,5)]
        self.assertEqual(bind([a,b]),[21,19])
        self.assertEqual(bind([b,a]),[19,21])
        self.assertEqual(bind([a]),[21])
        for goals in ([],[b,b],[a,b,a],[dict(task=a['task']+'!')]):
            with self.assertRaises(ValueError):
                bind(goals)

    def test_signal_sequence_requires_exact_order_and_identity(self):
        a,b=[dict(task=Path(__file__).with_name(n).read_text().strip())
             for n in ('draft_task.txt','next_cube.txt')]
        self.assertEqual(bind([a,b],'R06S031'),[19,21])
        self.assertEqual(bind([a],'R06S031'),[19])
        for goals in ([],[b],[b,a],[a,a],[a,b,a]):
            with self.assertRaises(ValueError):
                bind(goals,'R06S031')
        with self.assertRaises(ValueError):
            bind([a,b],'R06S030')
