"""Reuse the existing Native reply validator with asynchronous monitored transport."""
import json,time
from http.client import HTTPConnection
from rua_r04a.free import Service

class MonitoredService(Service):
    def __init__(self,*args,run_id,**kwargs):
        super().__init__(*args,**kwargs)
        self.run_id=run_id
        self.last_request_id=None
        self.latest_progress=None
    def once(self,method,path,value=None):
        c=HTTPConnection('127.0.0.1',self.port,timeout=self.timeout)
        try:
            c.request(method,path,None if value is None else json.dumps(value,allow_nan=False).encode(),{'Content-Type':'application/json'})
            r=c.getresponse()
            return r.status,json.loads(r.read())
        finally:c.close()
    def request(self,method,path,value=None):
        if method!='POST' or path!='/infer':
            return super().request(method,path,value)
        rid=value['client_request_id']
        self.last_request_id=rid
        code,reply=self.once('POST','/submit',dict(value,run_id=self.run_id))
        if code!=202 or reply['identity']['request_id']!=rid:
            raise ConnectionError('request not accepted or identity mismatch')
        identity=reply['identity']
        while True:
            code,state=self.once('GET','/requests/'+rid)
            if code!=200 or state['identity']!=identity:raise ConnectionError('query identity mismatch')
            self.latest_progress=state['progress']
            if 'response' in state:return state['response']
            if 'cancelled' in state or 'failure' in state:raise ConnectionError('request ended without complete inference result')
            time.sleep(.2)
