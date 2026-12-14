"""Frozen-next-call probe. No future turns, no execution."""
from pre18g import read,local,Path,time,sys,json

def decision(m):
    tc=m.get("tool_calls") or []
    return [f['function']['name'] for f in tc] or ["no_tool"]

def main(r,review,out):
    out.mkdir()
    for i,k in enumerate(['C2','P2','J2','P','C']):
        p=r/read(r/'Q18f'/k/'run.json')['run']
        e=read(p/'events.json')
        c=next(c for c in e['calls'] if c['tool']=='prepare_grasp_preview' and c['result'].get('options'))
        modes=['direct','full','crop']
        for mode in modes[i%3:]+modes[:i%3]:
            d=read(p/f"{c['i']+1}.request.json")
            m=d['messages'][-1]
            assert m['role']=='tool' and m['tool_call_id']==c['id']
            z=json.loads(m['content'])
            assert z==c['result']
            if mode!='direct':
                a=read(review/f'{k}_{mode}.response.json')['response']['choices'][0]['message']['content'].lower().strip().rstrip('.')
                assert a in ('yes','no')
                z['independent_visual_estimate']=dict(question='Does the selected region match the locate query?',answer=a,fallible=True)
                m['content']=json.dumps(z,ensure_ascii=False)
            dst=out/f'{k}_{mode}'
            dst.with_suffix('.request.json').write_text(json.dumps(d))
            t=time.monotonic()
            y=local(d)
            dst.with_suffix('.response.json').write_text(json.dumps(dict(response=y,elapsed=time.monotonic()-t)))
            print(k,mode,decision(y['choices'][0]['message']),flush=True)

if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
