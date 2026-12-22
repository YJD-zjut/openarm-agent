"""Archived one-decision comparisons. No tool execution or simulator."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import time

from r01_v2_count import count,usage
from rua_r05.motion_history import expand
from rua_r05.signal_history import check,one

TURNS=(79,84,97,110)

def build(root):
    hashes={}
    with one(root.glob('?'*32+'.jsonl')).open() as stream:
        for line in stream:
            e=json.loads(line)
            if e['kind']=='preflight':
                hashes[e['turn']]=e['wire']
                if e['turn']==110:break
    def wire(i):
        data=(root/f'{i}.wire').read_bytes()
        check(sha256(data).hexdigest()==hashes[i],'original request')
        return json.loads(data)
    rows=[]
    for j,n in enumerate(TURNS):
        w=wire(n)
        history=[one(m for m in wire(turn)['messages'] if m['role']=='tool')
                 for turn in ((63,64),(64,80),(80,85),(85,98))[j]]
        a,b=[json.loads(m['content']) for m in history]
        check(a['status']==b['status']=='motion_completed','prior receipts')
        shot=one(json.loads(m['content'][0]['text']) for m in w['messages']
                 if isinstance(m['content'],list) and m['content'][0]['text'].startswith('{"snapshot"'))
        state=shot['body']
        check(all(state[k]==b['body'][k] for k in ('id','eef','steps','time','contact_checks')),'current boundary')
        check(all(r['execution'] not in json.dumps(w['messages']) for r in (a,b)),'execution ids already present')
        log=SimpleNamespace(id=b['execution'].split('/')[0],op=b['operation_number'])
        session=SimpleNamespace(unknown=False,readonly=False,diagnostic=False,log=log,event=lambda *a,**k:None)
        candidate=expand(session,w,history)
        check(candidate is not w and candidate['messages'][3:]==w['messages'][3:] and
              candidate['messages'][:2]==w['messages'][:2] and
              dict(candidate,messages=w['messages'],max_tokens=w['max_tokens'])==w,'projection scope')
        label=json.loads(candidate['messages'][2]['content'].splitlines()[1])
        check([label[k]['execution'] for k in ('start','end')]==[a['execution'],b['execution']],'pair source')
        for mode,payload in [('base',w),('pair',candidate)][::1 if j%2==0 else -1]:
            prompt=count(payload,output_limit=payload['max_tokens'],adaptive=True,engine_window=True)
            check(prompt+payload['max_tokens']==32760,'capacity')
            raw=(root/f'{n}.wire').read_bytes() if mode=='base' else json.dumps(payload).encode()
            meta=dict(tag=f'R05D{34+len(rows):03d}',turn=n,mode=mode,parent=hashes[n],prompt=prompt,
                      limit=payload['max_tokens'],sha=sha256(raw).hexdigest(),step=state['steps'],
                      visible=state['contact_checks'],adjacent_tcp_delta=label['tcp_delta_world_m'] if mode=='pair' else None)
            rows.append((meta,raw))
    return rows

def run(rows,out,send):
    out.mkdir()
    for row,raw in rows:
        f=out/row['tag']
        check(sha256(raw).hexdigest()==row['sha'],'input drift')
        f.with_suffix('.wire').write_bytes(raw)
        start=time.monotonic()
        status,data=send(raw,float('inf'),timeout=None)
        f.with_suffix('.response').write_bytes(data)
        check(status==200,'response status')
        response=json.loads(data)
        cost=usage(row['prompt'],response,output_limit=row['limit'])
        choice=one(response['choices'])
        m=choice['message']
        report=dict(**row,seconds=time.monotonic()-start,response_sha=sha256(data).hexdigest(),
                    total=cost,finish=choice['finish_reason'],text=m.get('content'),calls=m.get('tool_calls'))
        f.with_suffix('.json').write_text(json.dumps(report,indent=2))
        print(row['tag'],cost,choice['finish_reason'],flush=True)

if __name__=='__main__':
    import sys
    root,manifest=map(Path,sys.argv[1:3])
    import urllib.request
    with urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5) as f:
        model=one(m for m in json.load(f)['data'] if m['id']=='qwen4')
    check(model['status']['value']=='loaded' and model['meta']['n_ctx']==32768,'local model')
    rows=build(root)
    meta=[r for r,_ in rows]
    if len(sys.argv)==3:
        print(json.dumps(meta,indent=2))
    elif len(sys.argv)==4:
        from r01_v2_agent import send_http
        check(meta==json.loads(manifest.read_bytes()),'frozen manifest')
        run(rows,Path(sys.argv[3]),send_http)
    else:raise ValueError('original, manifest and optional new output path required')
