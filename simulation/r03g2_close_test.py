"""Independent closeout counterexamples. No physical or model calls."""
from unittest import TestCase
from unittest.mock import Mock
from rua_g2.service import Native,PROFILE,REVISION
from rua_g.test_open import generate
class ServiceRecovery(TestCase):
 def test_not_sent_can_revalidate(self):
  client=Native(32768)
  ready=dict(profile=PROFILE,revision='wrong',ready=True,verified=32768,capacity=32768,echo_id=True)
  response=generate(17000,[1],32768)[0]
  def reply(method,path,value=None):
   if method=='GET':return dict(worker=ready,alive=True)
   return dict(response,bridge_request_id='receipt-a',client_request_id=value['client_request_id'],revision=REVISION)
  client.request=Mock(side_effect=reply)
  wire=dict(profile=PROFILE,model='qwen4',messages=[],tools=[])
  self.assertEqual(client(wire)['delivery'],'not_sent')
  self.assertEqual(client.request.call_count,1)
  ready['revision']=REVISION
  self.assertEqual(client(wire)['delivery'],'reply_received')
  self.assertEqual(client.request.call_count,3)
  # A duplicate server receipt is uncertain and cannot be retried.
  self.assertEqual(client(wire)['delivery'],'unknown')
  count=client.request.call_count
  with self.assertRaises(RuntimeError):client(wire)
  self.assertEqual(client.request.call_count,count)

class ReceiptFinite(TestCase):
 def test_recorded_receipt_rejects_nonfinite_time(self):
  import json,copy
  from pathlib import Path
  from r03g2_carriage import transferable
  for tag in ('G2S40','G2S41'):
   source=Path('r03c_data')/tag/'control/audit.jsonl'
   a=next(x for x in map(json.loads,source.read_bytes().splitlines()) if x['error']=='endpoint_residual')
   self.assertTrue(transferable(a))
   for value in (float('nan'),float('inf'),-float('inf')):
    b=copy.deepcopy(a);b['samples'][3][2]=value
    self.assertFalse(transferable(b))
