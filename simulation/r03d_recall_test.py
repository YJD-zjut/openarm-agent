import json,unittest
from r03d_recall import examples

class Archive(unittest.TestCase):
    def test_unprivileged(self):
        records=examples()
        self.assertEqual(len({r['id'] for r in records}),4)
        self.assertEqual([r['effects'][-1]['status'] for r in records],
                         ['interrupted','motion_completed','unknown','motion_completed'])
        self.assertIsNone(records[2]['effects'][-1]['contacts'])
        for key in ('xyz','position','target','placement','object_id','verified','eef','lift_mm'):
            self.assertNotIn(key,json.dumps(records))
