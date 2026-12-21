"""Single attempt, local bridge. A timeout never authorizes another attempt."""
from http.client import HTTPConnection
import json
from uuid import uuid4
from deploy.monitor.open_worker import PROFILE
from rua_g2.episode import execute

REVISION = '851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a'


class Native:
    def __init__(self, verified, port=18439, timeout=300, thinking=None):
        if type(verified) is not int or verified<=0:
            raise ValueError('need site verified capacity')
        if thinking is not None and type(thinking) is not bool:
            raise ValueError('thinking mode must be explicit boolean')
        self.thinking=thinking
        self.port,self.timeout,self.verified = port,timeout,verified
        self.seen = set()
        self.blocked = False

    def request(self, method, path, value=None):
        conn = HTTPConnection('127.0.0.1',self.port,timeout=self.timeout)
        try:
            data = None if value is None else json.dumps(value,allow_nan=False).encode()
            conn.request(method,path,data,{'Content-Type':'application/json'})
            r = conn.getresponse()
            if r.status!=200:
                raise ConnectionError(r.status)
            return json.loads(r.read())
        finally:
            conn.close()

    def __call__(self, wire):
        if self.blocked:
            raise RuntimeError('uncertain or closed session')
        self.blocked = True
        key = uuid4().hex
        def failure(code,delivery):
            return dict(profile=PROFILE,error=code,delivery=delivery,client_request_id=key)
        try:
            info = self.request('GET','/')
            ready = info['worker']
            cap = ready['capacity']
            if self.thinking is not None and ready.get('thinking_mode') is not self.thinking:
                raise ValueError('unexpected thinking mode')
            if not (info['alive'] is True and ready['ready'] is True and
                    ready['revision']==REVISION and ready['profile']==PROFILE and
                    ready.get('echo_id') is True and type(ready['verified']) is int and
                    ready['verified']==self.verified and type(cap) is int and 0<cap<=self.verified and
                    wire.get('profile')==PROFILE and wire.get('model')=='qwen4' and 'max_tokens' not in wire):
                raise ValueError('profile')
        except Exception:
            # No POST occurred. A later call may revalidate a corrected service.
            self.blocked = False
            return failure('configuration_error','not_sent')
        try:
            r = self.request('POST','/infer',dict(wire,client_request_id=key))
            bridge = r['bridge_request_id']
            if self.thinking is not None and r.get('thinking_mode') is not self.thinking:
                raise ValueError('reply thinking mode mismatch')
            if (not isinstance(bridge,str) or not bridge or bridge in self.seen or
                    r.get('client_request_id')!=key or r.get('revision')!=REVISION or
                    r.get('profile')!=PROFILE or r.get('model')!='Qwen3.5-4B' or
                    type(r.get('capacity')) is not int or r['capacity']!=cap):
                raise ValueError('unbound reply')
        except Exception as exc:
            return dict(failure('delivery_unknown','unknown'),transport=type(exc).__name__)
        self.seen.add(bridge)
        if r.get('service_terminal') is True:
            from rua_r04a.failure import terminal
            if terminal(r):
                return dict(r,delivery='reply_received')
            return dict(failure('accounting_error','reply_received'),raw_response=r)
        try:
            p = r['prompt_tokens']
            if type(p) is not int or p<=0 or type(r['available_tokens']) is not int or r['available_tokens']!=cap-p:
                raise ValueError()
            if p>=cap:
                if r.get('error')!='context_limit' or r.get('choices') or r.get('token_ids'):
                    raise ValueError()
            else:
                ids,u = r['token_ids'],r['usage']
                if (not isinstance(ids,list) or any(type(i) is not int or i<0 for i in ids)
                        or u['prompt_tokens']!=p or u['completion_tokens']!=len(ids)
                        or u['total_tokens']!=p+len(ids) or p+len(ids)>cap
                        or r.get('error')=='context_limit'):
                    raise ValueError()
        except (KeyError,ValueError,TypeError):
            return dict(failure('accounting_error','reply_received'),raw_response=r)
        self.blocked = bool(r.get('error'))
        return dict(r,delivery='reply_received')


def isolated(tag,case,goal,verified):
    return execute(tag,case,goal,Native(verified))
