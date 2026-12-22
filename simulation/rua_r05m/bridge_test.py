"""Real HTTP/process fault controls with an explicitly synthetic CPU worker."""
import unittest,tempfile,subprocess,sys,os,json,socket,time,urllib.request,urllib.error
from pathlib import Path
FAKE='''import sys,json,time
print(json.dumps(dict(ready=True,revision='synthetic-test-only')),flush=True)
for line in sys.stdin:
 r=json.loads(line)
 text=r['messages'][0]['content']
 if text=='hang':
  while True:time.sleep(.1)
 if text=='malformed':print('NOT JSON',flush=True);continue
 reply=dict(client_request_id='wrong' if text=='mismatch' else r['client_request_id'],test_only=True)
 print(json.dumps(reply),flush=True)
'''
class BridgeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.p=Path(self.tmp.name);fake=self.p/'worker.py';fake.write_text(FAKE)
  with socket.socket() as s:s.bind(('127.0.0.1',0));self.port=s.getsockname()[1]
  self.log=(self.p/'log').open('w');self.addCleanup(self.log.close)
  self.proc=subprocess.Popen([sys.executable,'-m','rua_r05m.bridge','--worker',str(fake),'--model','synthetic','--output',str(self.p/'service'),'--service','synthetic-test','--gpu','none','--port',str(self.port)],stdout=self.log,stderr=self.log)
  self.addCleanup(self.stop)
  for _ in range(100):
   if (self.p/'service/ready.json').exists():
    try:self.call('/');break
    except OSError:pass
   if self.proc.poll() is not None:raise RuntimeError((self.p/'log').read_text())
   time.sleep(.02)
  else:raise AssertionError('synthetic startup did not complete')
 def stop(self):
  if self.proc.poll() is None:self.proc.terminate();self.proc.wait(timeout=8)
 def call(self,path,data=None):
  req=urllib.request.Request('http://127.0.0.1:'+str(self.port)+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=8) as r:return r.status,json.load(r)
  except urllib.error.HTTPError as e:return e.code,json.load(e)
 def submit(self,key,text):return self.call('/submit',dict(client_request_id=key,messages=[dict(content=text)],tools=[]))
 def terminal(self,key):
  for _ in range(100):
   state=self.call('/requests/'+key)[1]
   if any(k in state for k in ['response','failure','cancelled']):return state
   time.sleep(.01)
  raise AssertionError('synthetic response missing')
 def test_wrong_response_id_is_failure(self):
  self.assertEqual(self.submit('one','mismatch')[0],202)
  s=self.terminal('one');self.assertIn('failure',s);self.assertNotIn('response',s)
 def test_malformed_response_is_failure(self):
  self.assertEqual(self.submit('one','malformed')[0],202)
  self.assertIn('failure',self.terminal('one'))
 def test_hang_stays_queryable_without_progress_and_cancels_exact_worker(self):
  self.assertEqual(self.submit('one','hang')[0],202)
  self.assertEqual(self.submit('one','hang')[0],409)
  self.assertEqual(self.submit('two','normal')[0],409)
  s=self.call('/requests/one')[1]
  self.assertIsNone(s['progress']['generated_tokens'])
  self.assertEqual(self.call('/cancel',dict(request_id='two'))[0],404)
  self.assertTrue(self.call('/')[1]['alive'])
  result=self.call('/cancel',dict(request_id='one'))[1]
  self.assertTrue(result['worker_reaped']);self.assertFalse(result['generation_complete'])
  self.assertFalse(self.call('/')[1]['alive'])
  self.assertEqual(self.submit('new','normal')[0],503)
 def test_normal_reply_terminal_then_cancel_refused(self):
  self.submit('one','normal');self.assertIn('response',self.terminal('one'))
  self.assertEqual(self.call('/cancel',dict(request_id='one'))[0],409)
if __name__=='__main__':unittest.main()
