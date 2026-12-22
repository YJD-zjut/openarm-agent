"""Offline transport controls using immutable original service replies, never dispatch."""
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
import tempfile
from rua_r05m.session_binding import BoundService, check_progress, fingerprint
from rua_r05m.client import MonitoredService


def main(service):
    load=lambda p:json.loads(p.read_bytes())
    root=Path(os.environ["R04_OUTPUT"])
    ready=load(service/'ready.json')
    endpoint=dict(service_id='R05M-M03-S14',worker_pid=load(service/'pid.json')['worker'],
                  gpu="0",model_revision=ready["revision"])
    verified=[]
    for f in sorted(service.glob("*.wire.json")):
        q=load(f)
        rid=q["client_request_id"]
        ident=load(service/(rid+".identity.json"))
        response=load(service/(rid+".response.json"))
        progress=load(service/"requests"/rid/"status.json")
        bound=BoundService(ready['verified'],run_id=ident['run_id'],thinking=False,
                           endpoint=endpoint,journal=root/rid)
        scenario="original"
        def once(method,path,value=None):
            if path=="/":
                return 200,dict(worker=ready,alive=True,active=None,
                      deployment=endpoint if scenario!="endpoint" else dict(endpoint,gpu="3"))
            i=ident
            p=progress
            r=response
            if scenario=="other_run":
                i=dict(i,run_id="someone-else")
                p=dict(p,identity=i)
            if scenario=="other_worker":
                i=dict(i,worker_pid=i["worker_pid"]+1)
                p=dict(p,identity=i)
            if path=="/submit":
                posts.append(value)
                assert method=="POST" and value==dict(q,run_id=ident['run_id'])
                if scenario=="lost_ack":raise TimeoutError("acknowledgment unavailable")
                return 202,dict(accepted=True,identity=i)
            assert path=="/requests/"+rid and method=="GET"
            if scenario=="lost_query":raise ConnectionError("link gone")
            if scenario=="unrelated_progress":
                p=dict(p,identity=dict(ident,service_id="other"))
            if scenario=="unrelated_result":
                r=dict(r,bridge_request_id="other")
            result=dict(identity=i,worker_alive=True,progress=p,response=r)
            if scenario=="ambiguous":result['failure']=dict(error="late")
            if scenario=="partial":p['partial']=True
            return 200,result

        def simulate(client):
            client.once=once
            def prior_health(self, method, path, value=None):
                assert (method,path)==("GET","/")
                return once(method,path)[1]
            with patch("rua_g2.service.uuid4",return_value=SimpleNamespace(hex=rid)), \
                 patch("rua_r04a.free.Service.request",prior_health):
                return client({k:v for k,v in q.items() if k!="client_request_id"})
        posts=[]
        observed=simulate(bound)
        assert observed==dict(response,delivery="reply_received") and not bound.blocked
        rows=list(map(json.loads,(root/rid/(rid+".jsonl")).read_text().splitlines()))
        assert [v["event"] for v in rows]==["post_intent","accepted","sample","transport_response"]
        assert rows[0]["payload_fingerprint"]==fingerprint(q) and len(posts)==1
        assert rows[1]["identity"]==ident and rows[3]["response_fingerprint"]==fingerprint(response)
        verified.append(dict(rid=rid,total=response["usage"]["total_tokens"]))
    assert len(verified)==48
    cases={}
    for scenario in ("endpoint","other_run","other_worker","unrelated_progress","unrelated_result",
                     "lost_ack","lost_query","ambiguous","partial"):
        posts=[]
        old=MonitoredService(ready['verified'],run_id=ident['run_id'],thinking=False)
        original=simulate(old)
        posts=[]
        c=BoundService(ready['verified'],run_id=ident['run_id'],thinking=False,
                       endpoint=endpoint,journal=root/scenario)
        out=simulate(c)
        if scenario=="endpoint":
            assert not posts and out['delivery']=='not_sent'
        else:
            assert out['delivery']=='unknown' and c.blocked
            try:
                c(q)
            except RuntimeError:pass
            else:raise AssertionError("unknown resubmitted")
            assert len(posts)==1
            tail=json.loads((root/scenario/(rid+".jsonl")).read_text().splitlines()[-1])
            assert tail['event']=="unresolved" and not tail['automatic_resubmission']
        cases[scenario]=dict(prior=original["delivery"],candidate=out["delivery"],posts=len(posts))
    for p in (dict(progress,monotonic_ns=1),dict(progress,generated_tokens=-1)):
        try:check_progress(dict(identity=ident,progress=p),ident,progress)
        except ValueError:pass
        else:raise AssertionError("invalid progress")
    result=dict(verified=verified,endpoint=endpoint,controls=cases,model_requests=0,integrations=0,
                scope="Bound client and native accounting only. Existing A09 original replies with synthetic HTTP adapter, no live server or dispatcher. No claim of historical mismatches.")
    (root/"audit.json").write_text(json.dumps(result,indent=2))
    print(len(verified),sum(r['total'] for r in verified),cases)


if __name__=="__main__":
    main(Path(sys.argv[1]))
