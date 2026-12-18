import json,unittest
from pathlib import Path
from r03d_context import retain
from r03_context import shrink

class TestRetention(unittest.TestCase):
    def test_real(self):
        root=Path('r03c_data/C28')
        histories=[json.loads(p.read_bytes())['messages'] for p in root.glob('*.wire.refs')]
        full=max((h for h in histories if isinstance(h[2]['content'],list)),key=len)
        original=shrink(full)[2]['content']
        def points(active):
            s=retain(original,full,active)
            return [r['measured_surface_only_not_center'] for r in json.loads(s.partition('record. ')[2]) if 'measured_surface_only_not_center' in r]
        old=points(None)
        self.assertTrue(old)
        self.assertFalse(any(p['same_capture'] for p in old))
        a=dict(snapshot_id=old[0]['query']['snapshot_id'],state_id=old[0]['state_id'])
        self.assertTrue(points(a)[0]['same_capture'])
        self.assertFalse(points(dict(a,state_id='other'))[0]['same_capture'])
        self.assertFalse(points(dict(a,snapshot_id='other'))[0]['same_capture'])
        for p in old:
            self.assertIn(p['world_m'],[json.loads(m['content']).get('world_m') for m in full if m['role']=='tool'])
        suffix=' Recent historical reads (not live): [{"retrieval":25}]'
        self.assertEqual(retain(original+suffix,full,a),retain(original,full,a)+suffix)
        self.assertEqual(original,shrink(full)[2]['content'])
