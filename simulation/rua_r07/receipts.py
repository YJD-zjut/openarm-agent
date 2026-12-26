"""A04 offline consumer binding for the historical dual-image channel only."""
import json,sys
from pathlib import Path
from hashlib import sha256
from concurrent.futures import Future
from types import SimpleNamespace
from rua_r07m.handoff import Capture,Handoff
from rua_r07.paired import Offer
from rua_r06.reconcile import lines,check
from rua_r06.watch import render,caption
from rua_r05.duplex import MotionWindow
from r04_event import tap

def bind(root):
    es=lines(next(root.glob('?'*32+'.jsonl')))
    task,=[x for x in es if x['kind']=='current_user_task']
    stream=Handoff(root.name,'Panda','motion')
    refs={}
    for i,x in enumerate(lines(root/'clock.jsonl')):
        if x['kind']!='publish':continue
        n=x['step']
        src=tap(root/f'r05-frame-{n}.npz',root.name)
        check(src['step']==n and src['sim_s']==x['sim'],'source')
        c=Capture(root.name,'Panda','motion',i,caption(src),src['evidence'],task['id'],str(n))
        stream.add(c)
        refs[n]=c
    got={'main':{},'side':{}}
    def ack(who,raw,msg):
        packets=[c for c in refs.values() if any(m['role']=='user' and isinstance(m['content'],list)
            and m['content'][0].get('text','').startswith(c.source) for m in msg)]
        if packets:
            stream.acknowledge(who,sha256(raw).hexdigest(),packets)
            for p in packets:got[who].setdefault(p.state,[]).append(sha256(raw).hexdigest())
    for e in es:
        if e['kind']=='preflight':
            raw=(root/f"{e['turn']}.wire").read_bytes()
            check(sha256(raw).hexdigest()==e['wire'] and any(y['kind']=='delivery' and y['wire']==e['wire'] and y['accepted_response'] for y in es),'main')
            ack('main',raw,json.loads(raw)['messages'])
    before=stream.missing('main')
    replay=[]
    for e in es:
        if e['kind']!='auto_opinion':continue
        folder=root/'r07-opinion'
        raw=(folder/'1.wire').read_bytes()
        actual=json.loads(raw)
        src=e['source']
        picture=render(root,src)
        picture['content'][0]['text']=caption(src)+picture['content'][0]['text']
        for mode in ('latest-after','latest-during'):
            sent=[]
            window=MotionWindow()
            def submit(fn,path,metadata,payload):
                sent.append((window.is_set(),payload))
                return Future()
            o=Offer(mode,root,task['id'],task['task'],e['call_id'],SimpleNamespace(submit=submit))
            o.sample_once(src,picture)
            window.finish()
            o.returned(SimpleNamespace(event=lambda *a,**k:None,review_jobs={}),window,False,None)
            (after,w),=sent
            w['max_tokens']=actual['max_tokens'] # independently checked by analyze.py
            check(after==(mode=='latest-after') and json.dumps(w).encode()==raw,'same packet')
            replay.append([mode,after,sha256(raw).hexdigest()])
        ack('side',raw,actual['messages'])
    check(before==stream.missing('main'),'cross-consumer mutation')
    return dict(published=list(refs),receipts=got,matched_replay=replay)
if __name__=='__main__':print(json.dumps(bind(Path(sys.argv[1])),indent=2))
