"""Opt-in remote receipt journal. No dispatch, retries or action authority here."""
from hashlib import sha256
import json
import os
from pathlib import Path
import time

from rua_r05m.client import MonitoredService
from rua_g2.service import REVISION


def fingerprint(payload):
    return sha256(json.dumps(payload, sort_keys=True, separators=(",",":"),
                             allow_nan=False).encode()).hexdigest()


def check_identity(identity, request_id, run_id, endpoint):
    if (identity.get("request_id") != request_id or identity.get("run_id") != run_id
            or not isinstance(identity.get("bridge_id"),str) or not identity["bridge_id"]
            or type(identity.get("worker_pid")) is not int
            or any(identity.get(k) != endpoint[k] for k in ("service_id","gpu","model_revision","worker_pid"))):
        raise ValueError("wrong accepted identity")


def check_progress(state, identity, prior=None):
    if state.get("identity") != identity:
        raise ValueError("unbound query")
    p = state["progress"]
    if "identity" in p or p.get("phase") != "accepted":
        if p.get("identity") != identity:
            raise ValueError("unbound progress")
    t, n = p.get("monotonic_ns"), p.get("generated_tokens")
    if t is not None and (type(t) is not int or t<0):
        raise ValueError("invalid event time")
    if n is not None and (type(n) is not int or n<0):
        raise ValueError("invalid count")
    if prior is not None:
        if prior.get("monotonic_ns") is not None and (t is None or t<prior["monotonic_ns"]):
            raise ValueError("progress clock regression")
        if prior.get("generated_tokens") is not None and n is not None and n<prior["generated_tokens"]:
            raise ValueError("decode regression")
    terminal = [k for k in ("failure","cancelled","response") if k in state]
    if len(terminal)>1:
        raise ValueError("ambiguous transport terminal")
    if "cancelled" in state:
        c=state["cancelled"]
        if c.get("identity") != identity or c.get("request_id") != identity["request_id"]:
            raise ValueError("unbound cancellation")
    if "response" in state:
        r=state["response"]
        if (r["bridge_request_id"]!=identity["bridge_id"] or r["client_request_id"]!=identity["request_id"]
                or r["revision"]!=identity["model_revision"]):
            raise ValueError("unbound result")
        if not r.get("error") and (p.get("phase")!="completed" or p.get("partial") is not False
                                  or n!=len(r["token_ids"])):
            raise ValueError("unconfirmed generation")
    return p


class BoundService(MonitoredService):
    """A pinned site manifest must be obtained out of band at preflight.

    The native client still validates profile, response usage and terminal errors.
    A partially written journal or late service response is never an agent reply.
    """
    def __init__(self,*args,endpoint,journal,**kwargs):
        super().__init__(*args,**kwargs)
        self.endpoint=dict(endpoint)
        if (set(endpoint)!={"service_id","gpu","worker_pid","model_revision"} or
                any(not isinstance(endpoint[k],str) or not endpoint[k] for k in ("service_id","gpu"))
                or type(endpoint["worker_pid"]) is not int or endpoint["worker_pid"]<=0
                or endpoint["model_revision"]!=REVISION or not isinstance(self.run_id,str) or not self.run_id):
            raise ValueError("invalid deployment identity")
        self.out=Path(journal)
        self.out.mkdir(mode=0o700,parents=True,exist_ok=False)

    def request(self,method,path,value=None):
        if (method,path)==("GET","/"):
            # Old bridges require the original MonitoredService. Verify before any submit.
            status,health=self.once("GET","/")
            if (status!=200 or health.get("deployment")!=self.endpoint or
                    health["worker"].get("argument_feedback") is not True):
                raise ValueError("endpoint differs from approved deployment")
            return health
        if (method,path)!=("POST","/infer"):
            raise ValueError("unregistered endpoint")
        rid=value["client_request_id"]
        if not isinstance(rid,str) or len(rid)!=32 or any(c not in "0123456789abcdef" for c in rid):
            raise ValueError("native id required")
        self.latest_progress=None
        self.last_request_id=rid
        with (self.out/(rid+".jsonl")).open("x",encoding="utf-8") as dest:
            def record(event,*,durable=True,**data):
                row=dict(event=event,request_id=rid,wall_ns=time.time_ns(),
                         monotonic_ns=time.monotonic_ns(),**data)
                dest.write(json.dumps(row,allow_nan=False)+"\n")
                dest.flush()
                if durable:
                    os.fsync(dest.fileno())
            record("post_intent",run_id=self.run_id,endpoint=self.endpoint,
                   payload_fingerprint=fingerprint(value))
            try:
                status,ack=self.once("POST","/submit",dict(value,run_id=self.run_id))
                if status!=202 or ack.get("accepted") is not True:
                    raise ConnectionError("submit unconfirmed")
                identity=ack["identity"]
                check_identity(identity,rid,self.run_id,self.endpoint)
                record("accepted",identity=identity)
                while True:
                    code,state=self.once("GET","/requests/"+rid)
                    if code!=200:
                        raise ConnectionError("unconfirmed query")
                    p=check_progress(state,identity,self.latest_progress)
                    if p!=self.latest_progress:
                        record("sample",durable=False,worker_event=p)
                        self.latest_progress=p
                    if "response" in state:
                        r=state["response"]
                        record("transport_response",response_fingerprint=fingerprint(r),
                               native_validation="pending")
                        return r
                    if "failure" in state or "cancelled" in state or state.get("worker_alive") is False:
                        raise ConnectionError("inference terminal without usable response")
                    time.sleep(.2)
            except Exception as exc:
                record("unresolved",cause=type(exc).__name__,automatic_resubmission=False)
                raise
