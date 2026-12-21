from unittest import TestCase
from rua_g2.service import Native, PROFILE, REVISION
from rua_r04a.failure import failed_turn

class TestFailure(TestCase):
    def test_post(self):
        for delta,expected in [({},'service_exception'),({'client_request_id':'another'},'delivery_unknown'),
                               ({'thinking_mode':False},'delivery_unknown'),({'choices':[]},'accounting_error'),
                               ({'usage':{}},'accounting_error'),({'revision':'old'},'delivery_unknown')]:
            def transport(method,path,value=None):
                if method=='GET':
                    return dict(alive=True,worker=dict(ready=True,capacity=262144,verified=262144,
                              revision=REVISION,profile=PROFILE,echo_id=True,thinking_mode=True))
                r=failed_turn(value,MemoryError(),revision=REVISION,capacity=262144,
                              thinking=True,profile=PROFILE,oom=True)
                r.update(bridge_request_id='bridge',**delta)
                return r
            client=Native(262144,thinking=True)
            client.request=transport
            wire=dict(profile=PROFILE,model='qwen4')
            answer=client(wire)
            self.assertEqual(answer['error'],expected)
            self.assertNotIn('choices',answer)
            self.assertRaises(RuntimeError,client,wire)
    def test_no_identity(self):
        self.assertNotIn('client_request_id',failed_turn(None,ValueError(),revision=REVISION,
            capacity=262144,thinking=False,profile=PROFILE,oom=False))
