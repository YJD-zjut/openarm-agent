import unittest,json
from pathlib import Path
from r03d_choice_probe import inputs
from r03d_plan_memory import annotate

class Memory(unittest.TestCase):
    def test_real(self):
        a,b=inputs(Path('r03c_data/D19'))
        def previews(w):
            refs=json.JSONDecoder().raw_decode(w['messages'][2]['content'].partition('record. ')[2])[0]
            return {x['ref']:x['sampled_preview_only'] for x in refs if 'sampled_preview_only' in x}
        self.assertFalse(previews(a))
        records=previews(b)
        self.assertFalse(records['p1']['same_capture'])
        self.assertTrue(records['p2']['same_capture'])
        self.assertEqual(records['p2']['peak']['palm'],3353)
        b['messages'][2]=a['messages'][2]
        self.assertEqual(a,b)
    def test_duplicate(self):
        note='Historical references record. [{"ref":"p"},{"ref":"p"}] suffix'
        r=dict(ref='p',snapshot='s',state='x',args={},prediction=dict(peak={},end=None,limits='unknown'))
        for snap in (None,dict(snapshot_id='s',state_id='y'),dict(snapshot_id='other',state_id='x')):
            result=annotate(note,{'p':r},snap)
            self.assertTrue(result.endswith(' suffix'))
            self.assertEqual(result.count('"same_capture": false'),1)
