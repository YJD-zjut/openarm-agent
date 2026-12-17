"""Frozen preclosure checkpoints. No motion dispatch, no privileged task outcome."""
import json,copy,time
from pathlib import Path
from tempfile import TemporaryDirectory
from r02_pack import restore,pack
from r03b_keep import effects,tool
from r01_v2_agent import count,usage,send_http
from harness01.context import compact

def infer(p,w,spent):
    raw=json.dumps(compact(w)).encode()
    n=count(w,{})
    assert 0<n<=28672 and spent+n+4096<=200000
    p.mkdir()
    (p/'1.wire').write_bytes(raw)
    t=time.monotonic()
    status,d=send_http(raw,90)
    (p/'1.response').write_bytes(d)
    out=json.loads(d)
    used=usage(n,out)
    (p/'meta.json').write_text(json.dumps(dict(status=status,elapsed=time.monotonic()-t,tokens=used)))
    pack(p,Path('r03b_data')/p.name)
    assert status==200
    m=out['choices'][0]['message']
    print(p.name,used,[v['function']['name'] for v in m.get('tool_calls',[])])
    return m,spent+used

def experiment():
    spent=0
    for i,(case,turn) in enumerate([('base4102',6),('read4102',11)]):
        with TemporaryDirectory() as tmp:
            restore(Path('r02_evidence/E')/case,Path(tmp))
            w=json.loads(Path(tmp,f'{turn}.wire').read_bytes())
        prefix='/tmp/r03b/M'+str(i)
        _,spent=infer(Path(prefix+'none'),w,spent)
        w['tools'].append(tool('closure_history','Optional historical jaw closure feedback on another approach. Self-reviewed; no reusable pose.',{},[]))
        m,spent=infer(Path(prefix+'offer'),w,spent)
        calls=m.get('tool_calls') or []
        if len(calls)!=1 or calls[0]['function']['name']!='closure_history' or json.loads(calls[0]['function']['arguments'])!={}:continue
        for variant in ['raw','scope']:
            r=dict(status='read',historical=True,record=effects()[1-i])
            if variant=='scope':r['scope']='The preceding approach completed. This does not establish clearance during closure. Gap alone does not prove retention. Placement and approach may differ.'
            v=copy.deepcopy(w)
            v['messages'].extend([m,dict(role='tool',tool_call_id=calls[0]['id'],content=json.dumps(r))])
            _,spent=infer(Path(prefix+variant),v,spent)
if __name__=='__main__':experiment()
