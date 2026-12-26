"""Local socket transport fixtures. Not model inference or service recovery."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
import time

from rua_g2.service import REVISION
from .persistent_read import PersistentRead

OUT=Path(os.environ['R04_OUTPUT'])
ENDPOINT=dict(service_id='local_fixture',gpu='none',worker_pid=os.getpid(),model_revision=REVISION)
RID='a'*32
IDENTITY=dict(ENDPOINT,request_id=RID,run_id='fixture',bridge_id='fixture_bridge')


def scenario(name):
    counts={'submit':0,'get':0}
    fixture={}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,code,value):
            data=json.dumps(value).encode()
            self.send_response(code)
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass
        def do_POST(self):
            assert self.path=='/submit'
            value=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert value['client_request_id']==RID
            counts['submit']+=1
            if name=='lost_ack':time.sleep(.12)
            accepted=dict(IDENTITY)
            if name=='foreign_ack':accepted['worker_pid']+=1
            self.send(202,dict(accepted=True,identity=accepted))
        def do_GET(self):
            assert self.path=='/requests/'+RID
            counts['get']+=1
            i=counts['get']
            if name in ('delayed_read','changed_identity','stop_reader') and i==1:
                if name=='stop_reader':fixture['client'].request_stop()
                time.sleep(.12)
            if name=='incomplete_read' and i==1:
                self.send_response(200);self.send_header('Content-Length','80');self.end_headers()
                self.wfile.write(b'{');self.wfile.flush();self.close_connection=True;return
            if name=='missing_request':self.send(404,dict(error='not found'));return
            if name=='bad_json':
                self.send_response(200);self.end_headers();self.wfile.write(b'not json');return
            identity=dict(IDENTITY)
            if name=='changed_identity' and i>1:identity['worker_pid']+=1
            p=dict(identity=identity,phase='completed',partial=False,generated_tokens=1,monotonic_ns=1)
            r=dict(client_request_id=RID,bridge_request_id='fixture_bridge',revision=REVISION,token_ids=[7])
            value=dict(identity=identity,progress=p,worker_alive=True,response=r)
            if name=='dead_worker':
                value.pop('response');value['worker_alive']=False
                p.update(phase='prefill_started',generated_tokens=0)
            self.send(200,value)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    client=PersistentRead(32768,port=server.server_port,timeout=.03,thinking=False,
                          endpoint=ENDPOINT,journal=OUT/name,run_id='fixture')
    fixture['client']=client
    response=None;error=None
    try:
        response=client.request('POST','/infer',dict(client_request_id=RID))
    except Exception as exc:
        error=type(exc).__name__
    finally:
        server.shutdown();thread.join();server.server_close()
    journal=list(map(json.loads,(OUT/name/(RID+'.jsonl')).read_text().splitlines()))
    transport=OUT/name/'query-transport.jsonl'
    saved=list(map(json.loads,transport.read_text().splitlines())) if transport.exists() else []
    assert counts['submit']==1
    if name in ('normal','delayed_read','incomplete_read'):
        assert response['client_request_id']==RID and error is None
        assert [x['event'] for x in journal][-1]=='transport_response'
    else:
        assert response is None and journal[-1]['event']=='unresolved'
    if name in ('lost_ack','foreign_ack'):assert counts['get']==0
    if name=='changed_identity':assert error=='ValueError'
    if name=='stop_reader':assert error=='ReadStopped' and counts['get']==1
    if name=='bad_json':assert error=='JSONDecodeError' and counts['get']==1
    if name in ('delayed_read','incomplete_read'):
        assert counts['get']==2
        assert [x['event'] for x in saved]==['query_transport_error','query_reconnected']
    assert client.read_identity is None
    return dict(scenario=name,counts=counts,error=error,journal_events=[x['event'] for x in journal],
                transport_events=[x['event'] for x in saved])


if __name__=='__main__':
    result=[scenario(name) for name in ('normal','delayed_read','lost_ack','changed_identity','stop_reader','bad_json','dead_worker','foreign_ack','incomplete_read','missing_request')]
    (OUT/'result.json').write_text(json.dumps(result,indent=2))
    print(result)
