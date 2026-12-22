"""Read-only accounting and completion validation after transport interruption."""
from pathlib import Path
import json,sys,copy
from rua_r04a.reconcile import read,catalog,classify
from rua_g2.service import REVISION
from deploy.monitor.open_worker import PROFILE
from rua_r04a.failure import terminal

def check(req,r,key):
    assert r['client_request_id']==req['client_request_id']
    assert r['bridge_request_id']==key and r['revision']==REVISION
    assert r['profile']==PROFILE and r['model']=='Qwen3.5-4B'
    assert type(r['capacity']) is int and r['capacity']==262144
    if terminal(r):return 'service_failure'
    assert not r.get('error')
    p,u,ids=r['prompt_tokens'],r['usage'],r['token_ids']
    assert type(p) is int and 0<p<r['capacity']
    assert r['available_tokens']==r['capacity']-p
    assert isinstance(ids,list) and all(type(i) is int and i>=0 for i in ids)
    assert u==dict(prompt_tokens=p,completion_tokens=len(ids),total_tokens=p+len(ids))
    assert p+len(ids)<=r['capacity']
    c,=r['choices']
    m=c['message']
    assert m['role']=='assistant'
    if c['finish_reason']=='tool_calls':
        calls=m['tool_calls']
        assert calls and len({x['id'] for x in calls})==len(calls)
        names={x['function']['name'] for x in req['tools']}
        for x in calls:
            assert x['type']=='function' and x['function']['name'] in names
            assert isinstance(json.loads(x['function']['arguments']),dict)
    else:
        assert c['finish_reason']=='stop' and isinstance(m['content'],str) and m['content'].strip()
    return 'complete_model_reply'

root=Path(sys.argv[1]);server=root/'16G0'
key='5f5d854374304065bb021e436ff55c76'
req=read(server/(key+'.wire'));r=read(server/(key+'.response'))
print(key,check(req,r,key),'server_only; never dispatch',r['usage'])
for field,value in [('client_request_id','other'),('bridge_request_id','other'),('error','bad'),('choices',[]),('token_ids',[])]:
    bad=copy.deepcopy(r);bad[field]=value
    try:check(req,bad,key)
    except (AssertionError,KeyError,ValueError,TypeError): print('rejected',field)
    else:raise AssertionError(field)
