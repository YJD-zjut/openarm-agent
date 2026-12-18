"""Loopback bridge to an existing frozen native21 JSON-line model worker."""
import argparse,json,subprocess,sys,threading,uuid,signal
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

def main():
 p=argparse.ArgumentParser();p.add_argument('--worker',required=True);p.add_argument('--model',required=True);p.add_argument('--output',required=True);p.add_argument('--port',type=int,default=18439);a=p.parse_args()
 root=Path(a.output);root.mkdir(parents=True,exist_ok=True)
 def stop(signum,frame):raise SystemExit(signum)
 signal.signal(signal.SIGTERM,stop)
 child=subprocess.Popen([sys.executable,a.worker,a.model,'cuda'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
 line=child.stdout.readline()
 if not line:raise RuntimeError('worker exited before readiness')
 ready=json.loads(line)
 if not ready.get('ready'):raise RuntimeError('worker not ready')
 (root/'ready.json').write_text(json.dumps(ready,indent=2));lock=threading.Lock()
 class Handler(BaseHTTPRequestHandler):
  def send(self,value,status=200):
   data=json.dumps(value).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
  def do_GET(self):self.send(dict(worker=ready,alive=child.poll() is None))
  def do_POST(self):
   request_id=uuid.uuid4().hex
   try:
    raw=self.rfile.read(int(self.headers['Content-Length']));request=json.loads(raw)
    if self.path!='/infer' or not isinstance(request.get('messages'),list) or not isinstance(request.get('tools'),list):raise ValueError('request')
    with lock:
     (root/(request_id+'.wire')).write_bytes(raw)
     if child.poll() is not None:raise RuntimeError('worker exited; execution unknown, do not automatically retry')
     child.stdin.write(json.dumps(request)+'\n');child.stdin.flush();line=child.stdout.readline()
     if not line:raise RuntimeError('worker lost; request outcome unknown')
     result=json.loads(line);result['bridge_request_id']=request_id
     (root/(request_id+'.response')).write_text(json.dumps(result));self.send(result)
   except Exception as e:self.send(dict(error=type(e).__name__+': '+str(e),request_id=request_id),500)
 try:ThreadingHTTPServer(('127.0.0.1',a.port),Handler).serve_forever()
 finally:
  if child.poll() is None:child.terminate()
if __name__=='__main__':main()
