import unittest,json,copy
from pathlib import Path
from r03d_sense import attach,KeptRecall

class Test(unittest.TestCase):
    def test_exact(self):
        ms=json.loads(Path('r03c_data/D36/10.wire.refs').read_bytes())['messages']
        origin=copy.deepcopy(ms)
        i=next(i for i,m in enumerate(ms) if KeptRecall.camera_pair(m))
        sn=json.loads(ms[i]['content'][0]['text'])['snapshot']
        out=attach(ms,sn,sn['state_id'],lambda: {'samples':0})
        self.assertEqual(ms,origin)
        self.assertEqual(out[i]['content'][1:],ms[i]['content'][1:])
        self.assertEqual(json.loads(out[i]['content'][0]['text'])['measured_aperture'],{'samples':0})
        for s,state in [(None,''),(sn,'different'),(dict(sn,snapshot_id='other'),sn['state_id'])]:
            self.assertEqual(attach(ms,s,state,self.fail),ms)
