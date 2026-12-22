from pathlib import Path
import json
import tempfile
import unittest
from hashlib import sha256
from rua_r05.review_exchange import attach


class Review(unittest.TestCase):
    def test_native_pair_and_identity(self):
        with tempfile.TemporaryDirectory() as d:
            run=Path(d)
            call=dict(id='actual',type='function',function=dict(name='review_at',arguments='{"step":20}'))
            data=json.dumps(dict(choices=[dict(message=dict(tool_calls=[call],content='not a tool'))])).encode()
            (run/'1.response').write_bytes(data)
            p=dict(epoch=1,source=dict(run=run.name),response_sha=sha256(data).hexdigest(),
                   call=['actual','review_at',dict(step=20)])
            src=dict(run=run.name,step=20)
            w=dict(messages=[{}, {}, dict(role='user',content=['image'])])
            v=attach(run,w,p,2,src)
            from r01_a11 import validate_batch
            live,=validate_batch(dict(finish_reason='tool_calls',message=dict(tool_calls=[call])),{})
            self.assertEqual(attach(run,w,dict(p,call=live),2,src),v)
            with self.assertRaises(ValueError):
                attach(run,w,dict(p,call=('other',*live[1:])),2,src)
            self.assertEqual(len(w['messages']),3)
            self.assertEqual(v['messages'][-1],w['messages'][-1])
            self.assertEqual(v['messages'][2],dict(role='assistant',content=None,tool_calls=[call]))
            self.assertEqual(v['messages'][3]['tool_call_id'],call['id'])
            for x,n,y in [(p,3,src),(p,2,dict(src,step=81)),(p,2,dict(src,run='other')),
                          (dict(p,response_sha='wrong'),2,src),(dict(p,call=None),2,src)]:
                with self.assertRaises(ValueError):attach(run,w,x,n,y)
