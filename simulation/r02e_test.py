import unittest,json
from r01_a11 import validate_batch
class Batch(unittest.TestCase):
 def test_batch(self):
    sn=dict(snapshot_id='one')
    def check(name='detail',a=sn,on=True):
        calls=[dict(type='function',id=str(i),function=dict(name=n,arguments=json.dumps(x))) for i,(n,x) in enumerate([(name,a),('surface_point',sn)])]
        return validate_batch(dict(message=dict(tool_calls=calls),finish_reason='tool_calls'),sn,spatial=on)
    for name in ['detail','hand_relation','surface_point']:self.assertEqual(len(check(name)),2)
    check('hand_geometry',{})
    for args in [('move',),('observe',),('maintain_pose',),('detail',{},),('detail',sn,False),('hand_geometry',sn)]:
        with self.assertRaises(ValueError):check(*args)
