import unittest,json
from pathlib import Path
from r03e_turns import describe

class Turns(unittest.TestCase):
    def test_wires(self):
        for t in [1,10,20]:
            raw=Path(f'r03c_data/D37/{t}.wire.refs').read_bytes()
            ms=json.loads(raw)['messages']
            new=describe(ms,t)
            self.assertEqual(ms,json.loads(raw)['messages'])
            self.assertEqual(ms[1:],new[1:])
            self.assertIn(f'({20-t} more',new[0]['content'])
            with self.assertRaises(ValueError):describe(new,t)
            with self.assertRaises(ValueError):describe(ms,21)
