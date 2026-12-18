import json
import unittest
import numpy as np
from rua_perception.professional import decode, WEIGHTS

class Response(unittest.TestCase):
    def test_identity_shape_range(self):
        def raw(p=.5, sha=WEIGHTS, n=1):
            return json.dumps(dict(weights_sha256=sha,query_count=n)).encode()+b'\n'+np.full(4,p,'<f4').tobytes()
        self.assertEqual(decode(raw(), (1,2,2))[1].shape,(1,2,2))
        for x in (raw(sha='other'),raw(n=2),raw(np.nan),raw(-1),raw(1.1),raw()[:-1]):
            with self.assertRaises(ValueError):
                decode(x,(1,2,2))
