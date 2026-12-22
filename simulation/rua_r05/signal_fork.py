"""Offline one response per cell. No action permissions, no physical branch execution."""
from pathlib import Path
import sys,json,urllib.request
from hashlib import sha256
from copy import deepcopy
from rua_r05.endpoint_probe import run,check,one
from r01_v2_count import count
from r04b_window import room

def build(base):
    info=json.loads((Path(__file__).parent/'results/D058-065/results.json').read_bytes())
    def wire(tag):
        row=one(r for r in info if r['tag']==tag)
        raw=(base/row['run']/'2.wire').read_bytes()
        check(sha256(raw).hexdigest()==row['verified']['turns'][1]['wire'],'source')
        return json.loads(raw)
    red,yellow=map(wire,['R05D059','R05D064'])
    def normalized(w):
        v=deepcopy(w)
        ms=v['messages']
        check(ms[2]['tool_calls'][0]['id']==ms[3]['tool_call_id'],'read identity')
        ms[2]['tool_calls'][0]['id']=ms[3]['tool_call_id']='id'
        ms[-1]['content']=[i for i in ms[-1]['content'] if i['type']!='image_url']
        return v
    check(normalized(red)==normalized(yellow),'nonvisual state')
    entries=[]
    seq=[('red',False),('yellow',False),('yellow',True),('red',True)]
    for profile in ('none','low'):
        for color,reverse in (seq if profile=='none' else reversed(seq)):
            w=deepcopy(red)
            w['messages'][-1]=deepcopy((red if color=='red' else yellow)['messages'][-1])
            text=w['messages'][1]
            original='Yellow means negative world X. Red means positive world X.'
            check(text['content'].endswith(original),'mapping')
            if reverse:
                text['content']=text['content'].replace(original,'Yellow means positive world X. Red means negative world X.')
            w['reasoning_effort']=profile
            w['max_tokens']=4096
            n=count(w,allow_none=profile=='none')
            w['max_tokens']=room(n)
            check(count(w,output_limit=w['max_tokens'],adaptive=True,engine_window=True,allow_none=profile=='none')==n,'count')
            raw=json.dumps(w).encode()
            entries.append((dict(tag=f'R05D{66+len(entries):03}',profile=profile,color=color,reverse=reverse,
                expected_sign=1 if (color=='red')!=reverse else -1,prompt=n,limit=w['max_tokens'],
                sha=sha256(raw).hexdigest()),raw))
    return entries

if __name__=='__main__':
    with urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5) as f:
        model=one(m for m in json.load(f)['data'] if m['id']=='qwen4')
    check(model['status']['value']=='loaded' and model['meta']['n_ctx']==32768,'service')
    rows=build(Path(sys.argv[1]))
    manifest=[m for m,_ in rows]
    if len(sys.argv)==2:print(json.dumps(manifest,indent=2))
    elif len(sys.argv)==4:
        from r01_v2_agent import send_http
        check(manifest==json.loads(Path(sys.argv[2]).read_bytes()),'freeze')
        run(rows,Path(sys.argv[3]),send_http)
    else:raise ValueError('runs [manifest fresh-output]')
