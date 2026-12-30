"""Paired last-request visual intervention only. No agent, tools or actuator dispatch."""
import json,hashlib,sys,base64,time,subprocess
from pathlib import Path
from rua_r07cm.gallery import frames
from rua_r08.retain import historical
from r01_v2_count import count,usage
from r01_v2_agent import send_http

def prepare(n,labels):
    p=Path((Path('runs/r08-jobs')/('R08S'+n)/'log').read_text().splitlines()[0])
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    assert events[-1]['kind']=='end' and events[-2]['kind']=='answer'
    t=events[-2]['turn']
    raw=(p/f'{t}.wire').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==[e['wire'] for e in events if e['kind']=='preflight'][-1]
    w=json.loads(raw)
    msg,=[m for m in w['messages'] if historical(m)]
    item=msg['content'][1]['image_url']
    source=base64.b64decode(item['url'].split(',')[1],validate=True)
    record=[e for e in events if e['kind']=='gallery_prepared' and e['grid']['image_sha256']==hashlib.sha256(source).hexdigest()][-1]
    keys=record['grid']['steps']
    args=dict(overview=record['camera'],from_step=keys[0],through_step=keys[-1])
    old,src,b=frames(p,args,native=True)
    assert old==record['grid'] and b==source
    if labels:
        new,after,b=frames(p,dict(args,step_labels=True),native=True)
        assert [(s['key'],s['evidence']) for s in src]==[(s['key'],s['evidence']) for s in after]
        item['url']='data:image/png;base64,'+base64.b64encode(b).decode()
        # The tool receipt identifies its unmodified output. This overlay is post-receipt.
    else:assert json.dumps(w).encode()==raw
    lim=w['max_tokens']
    num=count(w,output_limit=lim,adaptive=True,engine_window=True)
    return json.dumps(w).encode(),dict(parent=p.name,turn=t,overlay=labels,steps=keys,prompt=num,limit=lim,
        original=hashlib.sha256(source).hexdigest(),shown=hashlib.sha256(b).hexdigest())
def main(dest,send):
    dest.mkdir()
    code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    entries={}
    for n in ['009','006','008']:
        for variant in ([False,True] if n!='006' else [True,False]):
            name=n+('L' if variant else 'U')
            raw,r=prepare(n,variant)
            (dest/(name+'.wire')).write_bytes(raw)
            entries[name]=dict(r,sha=hashlib.sha256(raw).hexdigest(),code=code)
    (dest/'fixed.json').write_text(json.dumps(entries,indent=2))
    if not send:return
    for name,r in entries.items():
        raw=(dest/(name+'.wire')).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==r['sha']
        before=time.monotonic()
        status,b=send_http(raw,float('inf'),timeout=None)
        (dest/(name+'.response')).write_bytes(b)
        assert status==200
        out=json.loads(b)
        tokens=usage(r['prompt'],out,output_limit=r['limit'])
        with (dest/'cost.jsonl').open('a') as f:
            print(json.dumps(dict(name=name,tokens=tokens,elapsed_s=time.monotonic()-before,finish=out['choices'][0]['finish_reason'])),file=f)
if __name__=='__main__':
    assert __debug__ and sys.argv[1] in ('prepare','send')
    main(Path(sys.argv[2]),sys.argv[1]=='send')
