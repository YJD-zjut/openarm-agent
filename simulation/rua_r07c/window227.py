"""Read-only prefix diagnostics: preserve action-window endpoints, no answer selection."""
import json,sys,io,hashlib
from pathlib import Path
import numpy as np
from r02_live import message
from rua_r06.watch import caption
from rua_r07c import pair207 as runner
out=runner.out=Path('runs/R07WINDOW227')
def prepare():
    jobs=[]
    for case,t,order in [('S205R',11,'ldr'),('S209',15,'drl'),('S210',12,'rld')]:
        base=Path('rua_r07c/results/R07'+case)
        h=json.loads((base/'history.json').read_text())
        root=Path('runs')/h['run']
        manifest=(base/'originals.sha256').read_text().splitlines()
        def read(name):
            p=root/name
            b=p.read_bytes()
            assert hashlib.sha256(b).hexdigest()+'  '+str(p.relative_to('runs')) in manifest
            return b
        w=json.loads(read(f'{t}.wire'))
        w['max_tokens']=4096
        last=w['messages'].pop()
        def render(k):
            src=h['sources'][str(k)]
            raw=read(f'r05-frame-{k}.npz')
            assert 'sha256:'+hashlib.sha256(raw).hexdigest()==src['evidence']
            with np.load(io.BytesIO(raw)) as z:
                assert int(z['step'])==k and int(z['capture_ns'])<=src['published']
                msg=message(z)
            msg['content'][0]['text']=caption(dict(step=k,evidence=src['evidence']))+msg['content'][0]['text']
            return msg
        assert last==render(65)
        events=list(map(json.loads,read(next(root.glob('?'*32+'.jsonl')).name).splitlines()))
        win,=[r for r in events if r['kind']=='latest_window' and r['seen']==[60,65]]
        pre,=[r for r in events if r['kind']=='preflight' and r['turn']==t]
        assert win['projected'] and win['wall_ns']<=pre['wall_ns']
        print(case,win['mode'],[(s['step'],round((s['ready_ns']-win['returned_ns'])/1e6,2)) for s in win['stages']])
        for mode in order:
            prefix={'l':[],'d':[last],'r':[render(60)]}[mode]
            jobs.append(json.dumps(dict(w,messages=w['messages']+prefix+[last])).encode())
    out.mkdir()
    for i,r in enumerate(jobs,227):(out/f'{i}.wire').write_bytes(r)
    (out/'inputs.json').write_text(json.dumps([hashlib.sha256(r).hexdigest() for r in jobs]))
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='run':runner.run(227)
