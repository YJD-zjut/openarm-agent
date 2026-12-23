"""S022 post-withdrawal history replay, no simulator or tool dispatch."""
import json, sys
from pathlib import Path
from hashlib import sha256
from rua_r05.endpoint_probe import check,one,run
from r01_v2_count import count
from r04b_window import room

def build(root):
    ledger=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    check(ledger[-1]['kind']=='end','source unfinished')
    handoff=one(x for x in ledger if x['kind']=='research_followup')
    check(handoff['after_turn']==28,'task boundary')
    rows=[]
    for n,order in ((64,'orc'),(65,'cro')):
        src=(root/f'{n}.wire').read_bytes()
        record=one(x for x in ledger if x['kind']=='preflight' and x['turn']==n)
        check(sha256(src).hexdigest()==record['wire'],'source hash')
        variants=[]
        for mode in order:
            w=json.loads(src)
            check(w['reasoning_effort']=='low' and w['model']=='qwen4','model')
            field=w['messages'][2]
            heading,sep,text=field['content'].partition('record. ')
            refs,k=json.JSONDecoder().raw_decode(text)
            check(sep and one(x for x in refs if x['index']==75)['calls']==[] and
                  one(x for x in refs if x['index']==77)['calls'][0]['name']=='observe','window')
            check(json.dumps(refs,separators=(',',':'))==text[:k],'serialization')
            recent=[x for x in refs if x['index']>=77]
            outcomes=[x for x in recent if 'execution' in x]
            check(len(outcomes)==9 and outcomes[-1]['index']==170,'prior actions')
            if mode=='c':
                selected=recent
            elif mode=='r':
                selected=[x for x in refs if x not in outcomes]+outcomes
                check(sorted(selected,key=lambda x:x['index'])==refs,'changed information')
            else:
                selected=refs
            field['content']=heading+sep+json.dumps(selected,separators=(',',':'))+text[k:]
            check(mode!='o' or w==json.loads(src),'original changed')
            tokens=count(dict(w,max_tokens=4096))
            variants.append((mode,w,tokens))
        limit=min(room(t) for _,_,t in variants)
        for mode,w,tokens in variants:
            w['max_tokens']=limit
            check(count(w,output_limit=limit,adaptive=True,engine_window=True)==tokens,'count')
            raw=src if mode=='o' and w==json.loads(src) else json.dumps(w).encode()
            rows.append((dict(tag=f'R05D{117+len(rows):03}',source=root.name,turn=n,mode=mode,
                prompt=tokens,limit=limit,sha=sha256(raw).hexdigest()),raw))
    return rows

if __name__=='__main__':
    import urllib.request
    with urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5) as f:
        m=one(m for m in json.load(f)['data'] if m['id']=='qwen4')
    check(m['status']['value']=='loaded' and m['meta']['n_ctx']==32768,'service')
    rows=build(Path(sys.argv[1]))
    manifest=[r for r,w in rows]
    if len(sys.argv)==2:
        print(json.dumps(manifest,indent=2))
    elif len(sys.argv)==4:
        from r01_v2_agent import send_http
        check(manifest==json.loads(Path(sys.argv[2]).read_bytes()),'manifest mismatch')
        run(rows,Path(sys.argv[3]),send_http)
    else:
        raise ValueError('root [manifest output]')
