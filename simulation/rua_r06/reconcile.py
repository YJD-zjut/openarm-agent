"""Audit a completed inherited Panda run and an independent live inbox trace."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from rua_r05.exchanges import audit,unique
from rua_r05.ordered_placements import evaluate


def check(ok,why):
    if not ok:raise ValueError(why)


def lines(p):
    return list(map(json.loads,p.read_bytes().splitlines()))


def bind(events,clock,rows):
    timelines={}
    for kind in ('dispatch','boundary'):
        timelines[kind]=unique([e for e in events if e['kind']==kind],'execution')
    check(timelines['dispatch'].keys()==timelines['boundary'].keys(),'missing physical boundary')
    sent={}
    active=None
    for e in clock:
        if e['kind']=='pacing_boundary':active=e['execution']
        if e['kind']=='publish':
            check(e['step'] not in sent and active,'duplicate or unbound publication')
            sent[e['step']]=(active,e)
    check(rows[0]['kind']=='attach' and rows[-1]['kind']=='detach','shadow incomplete')
    attach=rows[0]['ns']
    frames=[]
    for row in rows:
        if row['kind']!='queued':continue
        p=row['source']
        check(p['run']==rows[0]['run'] and p['body']=='Panda','foreign packet')
        key,pub=sent.pop(p['step'])
        start=timelines['dispatch'][key]['wall_ns']
        stop=timelines['boundary'][key]['wall_ns']
        check(start<=p['capture_ns']<=pub['ns']<=stop and p['sim_s']==pub['sim'],'capture clock')
        check(p['capture_ns']<=p['received_ns']<=row['ns'],'receive clock')
        frames.append(dict(step=p['step'],execution=key,backlog=p['capture_ns']<attach,
                           ms=(p['received_ns']-p['capture_ns'])/1e6,
                           before_receipt=p['received_ns']<stop))
    check(not sent and len(frames)==rows[-1]['frames'],'missing sensor')
    return frames


def measure(root,shadow,*,manifest=None):
    chain=audit(root,'Panda')
    events=lines(next(root.glob('?'*32+'.jsonl')))
    rows=lines(shadow)
    check(rows[0]['run']==root.name,'wrong run')
    for row in rows:
        if row['kind']=='queued':
            p=row['source']
            path=root/f"r05-frame-{p['step']}.npz"
            digest=sha256(path.read_bytes()).hexdigest() if manifest is None else manifest[root.name+'/'+path.name]
            check('sha256:'+digest==p['evidence'],'packet')
    frames=bind(events,lines(root/'clock.jsonl'),rows)
    turns=[]
    consumed=0
    goal=None
    for e in events:
        if e['kind'] in ('current_user_task','research_followup'):goal=e
        if e['kind']!='preflight':continue
        i=e['turn']
        raw=(root/f'{i}.wire').read_bytes()
        check(sha256(raw).hexdigest()==e['wire'] and e['spent']==consumed,'wire or accounting')
        r=json.loads((root/f'{i}.response').read_bytes())
        u=r['usage']
        t=r['timings']
        check(u['prompt_tokens']==t['prompt_n']+t['cache_n']==e['flat'],'input count')
        check(t['cache_n']==u['prompt_tokens_details']['cached_tokens'],'cache accounting')
        consumed+=u['total_tokens']
        turns.append(dict(turn=i,goal=goal['id'],goal_verbatim=goal['task'] in raw.decode(),
                          cached=t['cache_n'],fresh=t['prompt_n'],prefill_ms=t['prompt_ms'],
                          completion=u['completion_tokens'],decode_ms=t['predicted_ms']))
    return dict(chain=chain,windows=evaluate(root),turns=turns,frames=frames,
                shadow_sha256=sha256(shadow.read_bytes()).hexdigest(),consumed=consumed)

if __name__=='__main__':
    root,shadow,*rest=map(Path,sys.argv[1:])
    refs={n:h for h,n in (line.split('  ',1) for line in rest[0].read_text().splitlines())} if rest else None
    print(json.dumps(measure(root,shadow,manifest=refs),indent=2,allow_nan=False))
