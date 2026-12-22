"""Condition on actual voluntary queries. No executor, no next message."""
import sys,json,urllib.request
from hashlib import sha256
from pathlib import Path
from rua_r05.endpoint_probe import check,one,run
from r01_v2_count import count
from r04b_window import room

def build(paths):
    out=[]
    for root,n,order in zip(paths,(67,23),('erc','cre'),strict=True):
        src=(root/f'{n}.wire').read_bytes()
        with one(root.glob('?'*32+'.jsonl')).open() as f:
            check(one(e for e in map(json.loads,f) if e['kind']=='preflight' and e['turn']==n)['wire']==sha256(src).hexdigest(),'preflight')
        for mode in order:
            w=json.loads(src)
            ms=w['messages']
            cid=one(t for m in ms for t in m.get('tool_calls',[]) if t['function']['name']=='closure_history')['id']
            m=one(m for m in ms if m.get('tool_call_id')==cid)
            r=json.loads(m['content'])
            check(r['status']=='read' and r['historical'] and len(r['records'])==2 and r['scope'],'original')
            for row in r['records']:
                check(json.dumps(w).count(row['execution'])==1,'duplicated record')
            if mode!='c':
                del r['scope']
                if mode=='e':r['records']=[]
                m['content']=json.dumps(r,separators=(',',':'))
            check(w['reasoning_effort']=='low','profile')
            w['max_tokens']=4096
            tokens=count(w)
            w['max_tokens']=room(tokens)
            check(count(w,output_limit=w['max_tokens'],adaptive=True,engine_window=True)==tokens,'count')
            check(mode!='c' or w==json.loads(src),'original drift')
            raw=src if mode=='c' else json.dumps(w).encode()
            out.append((dict(tag=f'R05D{80+len(out):03}',source=root.name,turn=n,mode=mode,
                prompt=tokens,limit=w['max_tokens'],sha=sha256(raw).hexdigest()),raw))
    return out

if __name__=='__main__':
    with urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5) as f:
        model=one(m for m in json.load(f)['data'] if m['id']=='qwen4')
    check(model['status']['value']=='loaded' and model['meta']['n_ctx']==32768,'service')
    rows=build(list(map(Path,sys.argv[1:3])))
    meta=[r for r,_ in rows]
    if len(sys.argv)==3:print(json.dumps(meta,indent=2))
    elif len(sys.argv)==5:
        from r01_v2_agent import send_http
        check(meta==json.loads(Path(sys.argv[3]).read_bytes()),'manifest')
        run(rows,Path(sys.argv[4]),send_http)
    else:raise ValueError('S014 S004 [manifest new_output]')
