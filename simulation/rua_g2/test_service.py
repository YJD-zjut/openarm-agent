from unittest import TestCase
from unittest.mock import Mock
from rua_g.test_open import generate
from rua_g2.service import Native,REVISION,PROFILE
from rua_g2.episode import General


class Service(TestCase):
    wire = dict(profile=PROFILE,model='qwen4',messages=[],tools=[])

    def setUp(self):
        self.ready = dict(profile=PROFILE,revision=REVISION,ready=True,verified=32768,
                          capacity=32768,echo_id=True)
        self.body = generate(17000,[7]*512+[1],32768)[0]
        self.client = Native(32768)
        self.client.request = Mock(side_effect=self.reply)

    def reply(self,method,path,p=None):
        if method=='GET':
            return dict(worker=self.ready,alive=True)
        return dict(dict(bridge_request_id='a',client_request_id=p['client_request_id'],
                         revision=REVISION),**self.body)

    def test_capacity(self):
        r = self.client(self.wire)
        self.assertEqual(r['usage']['completion_tokens'],513)
        self.assertEqual(r['available_tokens'],15768)
        self.assertEqual(self.client(self.wire)['delivery'],'unknown')  # replayed bridge id

    def test_wrong_service(self):
        self.ready.update(revision='wrong')
        self.assertEqual(self.client(self.wire)['delivery'],'not_sent')
        self.assertEqual(self.client.request.call_count,1)

    def test_late(self):
        self.body['client_request_id']='other'
        self.assertEqual(self.client(self.wire)['error'],'delivery_unknown')

    def test_mismatch(self):
        self.body['available_tokens']+=1
        self.assertEqual(self.client(self.wire)['error'],'accounting_error')

    def test_exhausted(self):
        self.body = generate(32768,[],32768)[0]
        self.assertEqual(self.client(self.wire)['error'],'context_limit')

    def test_no_response(self):
        self.client.request.side_effect = [dict(worker=self.ready,alive=True),TimeoutError()]
        r = self.client(self.wire)
        self.assertEqual(General('E05','place').failure(r),'delivery_unknown')
        with self.assertRaises(RuntimeError):
            self.client(self.wire)
        self.assertEqual(self.client.request.call_count,2)

class DeliveryIsolation(TestCase):
    def test_readiness_can_recheck_but_unknown_cannot(self):
        client=Native(32768)
        ok=dict(profile=PROFILE,revision=REVISION,ready=True,verified=32768,capacity=32768,echo_id=True)
        client.request=Mock(side_effect=[ConnectionError(),dict(worker=ok,alive=True),TimeoutError()])
        self.assertEqual(client(Service.wire)['delivery'],'not_sent')
        self.assertEqual(client(Service.wire)['delivery'],'unknown')
        with self.assertRaises(RuntimeError):
            client(Service.wire)
        self.assertEqual([c.args[0] for c in client.request.call_args_list],['GET','GET','POST'])
