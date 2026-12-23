"""Loopback single-worker service. Request IDs survive disconnected clients."""
import argparse,datetime,json,os,signal,subprocess,sys,threading,time,uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

def main():
    ap=argparse.ArgumentParser()
    for k in ('worker','model','output','service','gpu'):ap.add_argument('--'+k,required=True)
    ap.add_argument('--port',type=int,required=True)
    a=ap.parse_args();root=Path(a.output).resolve();root.mkdir(parents=True,exist_ok=False)
    (root/'requests').mkdir()
    env=dict(os.environ,R05_PROGRESS_ROOT=str(root/'requests'))
    child=subprocess.Popen([sys.executable,a.worker,a.model,'cuda'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,env=env,start_new_session=True)
    def stop(*_):raise SystemExit()
    signal.signal(signal.SIGTERM,stop)
    try:
        serve(a,root,child)
    finally:
        # Includes malformed/missing ready and bind failures. Only this child group.
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        if child.poll() is None:
            try:os.killpg(child.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                child.wait()


def serve(a,root,child):
    (root/'pid.json').write_text(json.dumps(dict(bridge=os.getpid(),worker=child.pid)))
    ready=json.loads(child.stdout.readline())
    if not ready.get('ready'):raise RuntimeError('worker not ready')
    (root/'ready.json').write_text(json.dumps(ready))
    deployment=dict(worker_pid=child.pid,service_id=a.service,gpu=a.gpu,model_revision=ready['revision'])
    lock=threading.RLock();active=None;identities={};terminal={}
    def save(name,value):
        temp=root/(name+'.tmp');temp.write_text(json.dumps(value,allow_nan=False));os.replace(temp,root/name)
    def process(req,identity):
        nonlocal active
        rid=identity['request_id']
        try:
            child.stdin.write(json.dumps(dict(req,_monitor=identity))+'\n');child.stdin.flush()
            line=child.stdout.readline()
            if not line:raise RuntimeError('worker ended without response')
            result=json.loads(line)
            if result.get('client_request_id')!=rid:raise ValueError('response identity mismatch')
            with lock:
                if rid in terminal:save(rid+'.late.json',result)
                else:save(rid+'.response.json',dict(result,bridge_request_id=identity['bridge_id']))
        except Exception as exc:
            with lock:
                if rid not in terminal:save(rid+'.failure.json',dict(error=type(exc).__name__,reason=str(exc),generation_complete=False))
        finally:
            with lock:
                if active==rid:active=None
    class Handler(BaseHTTPRequestHandler):
        def send(self,value,status=200):
            data=json.dumps(value).encode()
            try:
                self.send_response(status);self.send_header('Content-Length',str(len(data)));self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass
        def do_GET(self):
            # Snapshot under the state lock. Network writes must not hold it.
            value,status=self.snapshot()
            self.send(value,status)
        def snapshot(self):
            rid=self.path.removeprefix('/requests/')
            with lock:
                if self.path=='/':return dict(worker=ready,alive=child.poll() is None,active=active,deployment=deployment),200
                if rid not in identities:return dict(error='unknown_request'),404
                state=dict(identity=identities[rid],worker_alive=child.poll() is None)
                for name in ['response','failure','cancelled']:
                    p=root/(rid+'.'+name+'.json')
                    if p.exists():state[name]=json.loads(p.read_bytes())
                p=root/'requests'/rid/'status.json'
                state['progress']=json.loads(p.read_bytes()) if p.exists() else dict(phase='accepted',generated_tokens=None)
                progress=state['progress']
                last=progress.get('monotonic_ns')
                state['diagnostic']=dict(last_observed_progress_ns=last,
                    progress_age_s=None if last is None else (time.monotonic_ns()-last)/1e9,
                    generated_tokens=progress.get('generated_tokens'),
                    observation='no generation callback yet' if last is None else 'worker event, not GPU heartbeat')
                return state,200
        def do_POST(self):
            value,status=self.submit()
            self.send(value,status)
        def submit(self):
            nonlocal active
            try:req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            except Exception:return dict(error='invalid_json'),400
            with lock:
                if self.path=='/submit':
                    rid=req.get('client_request_id')
                    if not isinstance(rid,str) or not rid or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in rid):return dict(error='invalid_id'),400
                    if rid in identities:return dict(error='duplicate_request',request_id=rid),409
                    if active is not None:return dict(error='worker_busy',active=active),409
                    if child.poll() is not None:return dict(error='worker_unavailable'),503
                    if not isinstance(req.get('messages'),list) or not isinstance(req.get('tools'),list):return dict(error='invalid_payload'),400
                    identity=dict(request_id=rid,run_id=req.pop('run_id',rid),bridge_id=uuid.uuid4().hex,worker_pid=child.pid,model_revision=ready['revision'],service_id=a.service,gpu=a.gpu)
                    save(rid+'.wire.json',req);save(rid+'.identity.json',identity)
                    identities[rid]=identity;active=rid
                    threading.Thread(target=process,args=(req,identity),daemon=True).start()
                    return dict(accepted=True,identity=identity),202
                if self.path=='/diagnose':
                    rid=req.get('request_id')
                    if rid not in identities:return dict(error='unknown_request'),404
                    if active!=rid or child.poll() is not None:return dict(error='not_active'),409
                    identity=identities[rid]
                    report=dict(identity=identity,wall_ns=time.time_ns(),worker_exit=child.poll(),
                                stack_destination='worker stderr service log',stack_requested=False)
                    status=Path(f'/proc/{child.pid}/status')
                    report['process_status']=status.read_text() if status.exists() else None
                    try:
                        report['gpu']=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used,utilization.gpu','--format=csv'],text=True,timeout=3)
                    except Exception as exc:report['gpu_error']=type(exc).__name__
                    os.kill(child.pid,signal.SIGUSR1)
                    report['stack_requested']=True
                    save(rid+'.diagnostic.json',report)
                    return report,200
                if self.path=='/cancel':
                    rid=req.get('request_id')
                    if rid not in identities:return dict(error='unknown_request'),404
                    # Optional exact accepted identity rejects stale cross-service requests
                    # before touching the process. Existing request-ID callers remain valid.
                    identity=identities[rid]
                    if 'identity' in req and req['identity']!=identity:
                        return dict(error='cancel_identity_mismatch',identity=identity),409
                    if rid in terminal:return terminal[rid],200
                    if active!=rid or (root/(rid+'.response.json')).exists():return dict(error='already_terminal'),409
                    marker=dict(request_id=rid,identity=identity,cancel=True,requested_ns=time.time_ns())
                    folder=root/'requests'/rid
                    if folder.exists():(folder/'cancel.json').write_text(json.dumps(marker))
                    # A dedicated worker is the only cancellation target, including prefill.
                    if child.poll() is None:os.killpg(child.pid,signal.SIGTERM)
                    try:code=child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid,signal.SIGKILL);code=child.wait()
                    value=dict(request_id=rid,identity=identity,cancelled_ns=time.time_ns(),phase='cancelled',worker_exit=code,worker_reaped=True,generation_complete=False,usage=None,physical_stop=None)
                    terminal[rid]=value;save(rid+'.cancelled.json',value);active=None
                    return value,200
                return dict(error='unknown_endpoint'),404
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=='__main__':main()
