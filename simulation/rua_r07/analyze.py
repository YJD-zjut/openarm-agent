"""After exit. python -m rua_r07.analyze runs/<id> <output>."""
import sys,json
from pathlib import Path
from hashlib import sha256
from rua_r06.reconcile import lines,check
from rua_r06 import session_cost,draft_trace,latest_review,air_window
from rua_r06.watch import caption,render
from rua_r07.paired import payload
from rua_r05.exchanges import audit
from r04b_window import room

def analyze(root):
    ledger=lines(next(root.glob('?'*32+'.jsonl')))
    clock=lines(root/'clock.jsonl')
    fetch=lambda kind:[e for e in ledger if e['kind']==kind]
    task,=fetch('current_user_task')
    side=fetch('auto_opinion')
    rows=fetch('latest_window')
    sent=fetch('preflight')
    read=lambda p:json.loads(p.read_bytes())
    check(read(root/'re_window.json')['signal']=='aircue','profile')
    chain=None if ledger[-1].get('unknown') else audit(root,'Panda')['requests']
    out=dict(main_requests=chain,end=ledger[-1],side=None,reads=fetch('review_read'),frames=[])
    for w in rows:
        for st in w['stages']:
            step=st['step']
            raw=(root/f'r05-frame-{step}.npz').read_bytes()
            check('sha256:'+sha256(raw).hexdigest()==st['evidence'],'source')
            out['frames'].append(dict(execution=w['execution'],step=step,
                latest_projection=w['projected'] and step==w['seen'][-1],opinion=bool(side and step==side[0]['source']['step'])))
    if not side:
        check(not (root/'r07-opinion').exists(),'unaccounted job')
        return out
    e,=side
    w,=[x for x in rows if x['call_id']==e['call_id']]
    folder=root/'r07-opinion'
    c=read(folder/'candidate-1.json')
    s=c['source']
    check(e['source']==s and s['evidence']==w['stages'][0]['evidence'] and c['task']==task['id']==e['task'],'sample')
    image=render(root,s)
    image['content'][0]['text']=caption(s)+image['content'][0]['text']
    raw=(folder/'1.wire').read_bytes()
    resp=(folder/'1.response').read_bytes()
    check(sha256(raw).hexdigest()==c['wire'] and sha256(resp).hexdigest()==c['response_sha'],'side hash')
    expected=payload(task['task'],image)
    expected['max_tokens']=room(c['audit']['expected'])
    check(json.loads(raw)==expected,'same source reconstruction')
    t=w['returned_ns']
    at=s['capture_ns']
    check(at<=e['submitted_ns']<=c['send_ns']<=c['response_ns']<=c['ready_ns'],'order')
    last=max(x['ns'] for x in clock if x['kind']=='input' and w['start']<x['step']<=w['end'])
    wires=[x for x in sent if e['reference'].encode() in (root/f"{x['turn']}.wire").read_bytes()]
    main=next((x for x in sent if x['wall_ns']>=t),None)
    reply=json.loads(resp)
    out['side']=dict(execution=w['execution'],step=s['step'],latest=w['seen'][-1],ref_turns=[x['turn'] for x in wires],
        usage=reply['usage'],timings=reply['timings'],advice=reply['choices'][0]['message']['content'],
        ms_from_capture={k:round((v-at)/1e6,3) if v else None for k,v in dict(
        prepared=w['stages'][0]['ready_ns'],submitted=e['submitted_ns'],send=c['send_ns'],response=c['response_ns'],ready=c['ready_ns'],
        last_control=last,returned=t,main_preflight=main and main['wall_ns']).items()})
    return out

if __name__=='__main__':
    root,out=map(Path,sys.argv[1:])
    for name,fn in [('session_cost',session_cost.measure),('handoff',latest_review.review),('draft_trace',draft_trace.trace),('air_window',air_window.review),('coupling',analyze)]:
        (out/(name+'.json')).write_text(json.dumps(fn(root),indent=2,allow_nan=False)+'\n')
