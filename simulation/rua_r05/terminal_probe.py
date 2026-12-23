"""Offline: is prior measured history sufficient to prevent a false denial?"""
import json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.endpoint_probe import check,one,run
from r01_v2_count import count

def build(root):
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    def source(n):
        raw=(root/f'{n}.wire').read_bytes()
        check(sha256(raw).hexdigest()==one(e['wire'] for e in events if e['kind']=='preflight' and e['turn']==n),'input')
        return json.loads(raw)
    s=source(65)['messages'][2]['content'].partition('record. ')[2]
    refs,_=json.JSONDecoder().raw_decode(s)
    records=[x for x in refs if 'execution' in x and x['index']>=77]
    check(len(records)==9 and records[-1]['index']==170,'history')
    before=source(30)['messages']
    after=source(63)['messages']
    rows=[]
    for mode in ('original','images','records','both'):
        w=source(100)
        check(w['reasoning_effort']=='low' and w['model']=='qwen4' and
              {t['function']['name'] for t in w['tools']}=={'past_view','last_receipt'},'source')
        field=w['messages'][2]
        check(field['content'].startswith('Historical directory only.'),'projection')
        if mode in ('records','both'):
            field['content']+='\nHistorical execution records (not current): '+json.dumps(records,separators=(',',':'))
        if mode in ('images','both'):
            extra=[]
            for ms in (before,after):
                c=one(m['content'] for m in ms if isinstance(m['content'],list))
                check(c[1]['text']=='agentview','camera')
                extra.extend([dict(type='text',text='Historical agentview, snapshot '+json.loads(c[0]['text'])['snapshot']['snapshot_id']),c[2]])
            field['content']=[dict(type='text',text=field['content']),*extra]
        limit=w['max_tokens']=8192
        n=count(w,output_limit=limit,adaptive=True,engine_window=True)
        raw=json.dumps(w).encode()
        rows.append((dict(tag=f'R05D{127+len(rows)}',mode=mode,prompt=n,limit=limit,sha=sha256(raw).hexdigest()),raw))
    return rows
if __name__=='__main__':
    rows=build(Path(sys.argv[1]))
    manifest=[r for r,w in rows]
    if len(sys.argv)==2:
        print(json.dumps(manifest,indent=2))
    elif len(sys.argv)==4:
        from r01_v2_agent import send_http
        check(manifest==json.loads(Path(sys.argv[2]).read_bytes()),'manifest')
        run(rows,Path(sys.argv[3]),send_http)
    else:raise ValueError('root [manifest output]')
