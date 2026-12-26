"""Local-only adapter reusing R05 bridge ownership, receipts and progress."""
import argparse
import base64
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from uuid import uuid4

from rua_r05m.bridge import serve
from rua_r05m.binding_identity import check_identity
from .clip_service_worker import WEIGHTS

def once(port,method,path,value=None):
    connection=HTTPConnection('127.0.0.1',port,timeout=15)
    try:
        data=None if value is None else json.dumps(value,allow_nan=False).encode()
        connection.request(method,path,data,{'Content-Type':'application/json'})
        response=connection.getresponse()
        return response.status,json.loads(response.read())
    finally:connection.close()

class ClipClient:
    def __init__(self,port,deployment,run_id):
        self.port=port;self.deployment=dict(deployment);self.run=run_id
        self.records=[]

    def query(self,image,description,source):
        status,health=once(self.port,'GET','/')
        if (status!=200 or health['deployment']!=self.deployment or
                health['worker']['revision']!=WEIGHTS or not health['alive']):
            raise ValueError('professional service identity differs')
        rid=uuid4().hex
        payload=dict(client_request_id=rid,run_id=self.run,messages=[],tools=[],source=source,description=description,
                     image_sha256=__import__('hashlib').sha256(image).hexdigest(),
                     image_base64=base64.b64encode(image).decode())
        from PIL import Image
        with Image.open(io.BytesIO(image)) as decoded:payload['image_size']=[decoded.width,decoded.height]
        record=dict(request_id=rid,start_ns=time.monotonic_ns(),delivered=False,progress=[])
        self.records.append(record)
        status,ack=once(self.port,'POST','/submit',payload)
        if status!=202 or ack.get('accepted') is not True:raise ConnectionError('submit not confirmed')
        identity=ack['identity'];check_identity(identity,rid,self.run,self.deployment)
        record['identity']=identity
        previous=None
        while True:
            status,state=once(self.port,'GET','/requests/'+rid)
            if status!=200 or state['identity']!=identity:raise ValueError('foreign progress')
            p=state['progress']
            if p.get('phase')!='accepted' and p.get('identity')!=identity:raise ValueError('unbound progress')
            if previous and p.get('monotonic_ns',0)<previous.get('monotonic_ns',0):raise ValueError('progress regressed')
            if p!=previous:record['progress'].append(p);previous=p
            if 'response' in state:
                response=state['response'];break
            if any(k in state for k in ('failure','cancelled')) or not state['worker_alive']:
                raise ConnectionError('professional request ended without usable response')
            time.sleep(.02)
        if (response.get('error') or response['client_request_id']!=rid or response['bridge_request_id']!=identity['bridge_id'] or
                response['source']!=source or response['description']!=description or
                response['image_sha256']!=payload['image_sha256'] or response['weights_sha256']!=WEIGHTS or
                response['device']!=health['worker']['device'] or p.get('phase')!='completed'):
            raise ValueError('professional result unconfirmed or mismatched')
        import hashlib,numpy as np
        with np.load(io.BytesIO(base64.b64decode(response['probability_npz_base64'],validate=True)),allow_pickle=False) as stored:
            probability=stored['probability'].copy()
        if (probability.shape!=tuple(reversed(payload['image_size'])) or not np.isfinite(probability).all()
                or np.any(probability<0) or np.any(probability>1) or
                hashlib.sha256(probability.astype('<f4').tobytes()).hexdigest()!=response['probability_array_sha256']):
            raise ValueError('invalid probability response')
        record.update(end_ns=time.monotonic_ns(),delivered=True,forward_index=response['forward_index'])
        metadata={k:v for k,v in response.items() if k!='probability_npz_base64'}
        return probability,metadata

    def predict(self,view,queries):
        import cv2
        ok,data=cv2.imencode('.png',view.image)
        if not ok:raise ValueError('image encoding failed')
        # No query-count reduction. The same resident model processes each query.
        return [self.query(data.tobytes(),query,view.source) for query in queries]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--service',required=True)
    parser.add_argument('--device',choices=('cpu','cuda'),required=True)
    args=parser.parse_args()
    root=args.output.resolve();root.mkdir(exist_ok=False,parents=True);(root/'requests').mkdir()
    # Device/resource labels are explicit. The existing school's bridge is unchanged.
    args.gpu='cpu' if args.device=='cpu' else '0'
    child=subprocess.Popen([sys.executable,str(Path(__file__).with_name('clip_service_worker.py')),
             str(Path.home()/'rua-perception/clipseg'),args.device],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
             text=True,bufsize=1,start_new_session=True,
             env=dict(os.environ,R05_PROGRESS_ROOT=str(root/'requests'),HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false'))
    def stop(*_):raise SystemExit()
    signal.signal(signal.SIGTERM,stop)
    try:serve(args,root,child)
    finally:
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        if child.poll() is None:
            try:os.killpg(child.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                child.wait()

if __name__=='__main__':main()

class Resident:
    """Own a local professional service inside the enclosing registered user unit."""
    def __init__(self,output,service,device='cpu',port=19308):
        self.output=Path(output);self.service=service;self.device=device;self.port=port
    def __enter__(self):
        import socket
        with socket.socket() as check:check.bind(('127.0.0.1',self.port))
        self.log=self.output.with_suffix('.log').open('xb')
        self.child=subprocess.Popen([str(Path.home()/'rua-perception/env/bin/python'),'-m',
            'rua_r06m.clip_local_service','--port',str(self.port),'--output',str(self.output),
            '--service',self.service,'--device',self.device],stdout=self.log,stderr=subprocess.STDOUT)
        self.client=None
        try:
            while True:
                if self.child.poll() is not None:raise RuntimeError('professional service exited during startup')
                try:
                    code,health=once(self.port,'GET','/')
                    if code==200 and health['alive']:break
                except (OSError,ValueError):pass
                time.sleep(.1)
            self.worker=health['worker']['worker_pid']
            self.worker_birth=Path('/proc',str(self.worker),'stat').read_text().split(') ',1)[1].split()[19]
            self.client=ClipClient(self.port,health['deployment'],self.service)
            self.output.joinpath('client-health.json').write_text(json.dumps(health))
            return self.client
        except BaseException:
            self.__exit__(*sys.exc_info());raise
    def __exit__(self,*_):
        if self.client is not None:
            self.output.joinpath('client-records.json').write_text(json.dumps(self.client.records,indent=2))
        self.child.terminate()
        try:code=self.child.wait(timeout=10)
        except subprocess.TimeoutExpired:self.child.kill();code=self.child.wait()
        self.log.close()
        worker=Path('/proc',str(getattr(self,'worker',0)),'stat')
        same=worker.exists() and worker.read_text().split(') ',1)[1].split()[19]==self.worker_birth
        self.output.parent.joinpath('professional-release.json').write_text(json.dumps(
            dict(bridge_pid=self.child.pid,bridge_exit=code,worker_pid=getattr(self,'worker',None),
                 worker_same_birth_alive=same)))
        if same:raise RuntimeError('owned professional worker still alive')
