"""No executor. Compare review profiles on the identical archived image payload."""
from pathlib import Path
from hashlib import sha256
import sys
import json
from r01_v2_count import count
from r04b_window import room
from rua_r05.endpoint_probe import run, check, one


SHORT = 'Name possible visible obstacles near the yellow rectangular box. One short phrase only, or unknown if unclear.'


def build(root,short=False):
    folder=one((root/'reviews').iterdir())
    raw=(folder/'1.wire').read_bytes()
    packet=json.loads((folder/'result.json').read_bytes())['packet']
    check(packet['source']['step']==15 and packet['wire']==sha256(raw).hexdigest(),'source')
    rows=[]
    for tag,effort in ([('R05D100','none'),('R05D101','low')] if short else [('R05D098','none'),('R05D099','low')]):
        w=json.loads(raw)
        if short:
            w["messages"][1]["content"]=SHORT
        w.update(reasoning_effort=effort,max_tokens=4096)
        n=count(w,allow_none=True)
        w['max_tokens']=room(n)
        check(count(w,allow_none=True,output_limit=w['max_tokens'],adaptive=True,engine_window=True)==n,'size')
        if effort=='low' and not short:
            check(w==json.loads(raw),'reference drift')
        payload=raw if effort=='low' and not short else json.dumps(w).encode()
        rows.append((dict(tag=tag,mode=effort,prompt=n,limit=w['max_tokens'],
                          sha=sha256(payload).hexdigest()),payload))
    return rows


if __name__=='__main__':
    short = sys.argv[-1]=='--short'
    if short:
        sys.argv.pop()
    rows=build(Path(sys.argv[1]),short)
    meta=[r for r,_ in rows]
    if len(sys.argv)==2:
        print(json.dumps(meta,indent=2))
    else:
        from r01_v2_agent import send_http
        check(json.loads(Path(sys.argv[2]).read_bytes())==meta,'manifest')
        run(rows,Path(sys.argv[3]),send_http)
