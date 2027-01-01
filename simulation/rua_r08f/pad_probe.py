"""First closing decisions on a sealed, unmodified prefix. Read-only sends.
Every variant is a fresh response, not a continuation of an old operation.
No simulation, task oracle, interaction, execution or access to a tool runner.
"""
from pathlib import Path
from time import monotonic_ns
from hashlib import sha256
import json
import subprocess
import sys
import numpy as np
from r01_v2_count import token_batch,count,usage
from r04b_window import room
from r01_v2_agent import send_http
from .revision import ReadOnly,send
from .episode_check import run_dir,check,digest,lines
from .ledger import stream
from .approach_review import sealed
from .pad_view import Samples,add

# Source, decision turn, packet already present at this exact boundary.
BASE=(('SF071',8,4),('S015',5,3),('SF024',6,3),('SF072',6,4),('SF063',8,4))
ORDERS=(('raw','relative','absolute'),('absolute','relative','raw'),('relative','raw','absolute'),
        ('raw','absolute','relative'),('relative','absolute','raw'))
JOB=Path('runs/r08-jobs/R08F076')
OUT=Path('rua_r08f/F076')


def input_at(tag,t,index):
    d=run_dir(tag)
    base=Path('rua_r08/results/R08S015' if tag=='S015' else 'rua_r08f/'+tag[1:])
    read=sealed(d,base)
    log,=d.glob('?'*32+'.jsonl')
    events=lines(read(log.name))
    pre,=[k for k in events if k['kind']=='preflight' and k['turn']==t]
    check(len([k for k in events if k['kind']=='charge' and k['turn']==t])==1,'not sealed')
    cursor=Samples()
    for k in events:
        if k is pre:break
        cursor.record(k['kind'],k['id'],k)
    path=read(str(t)+'.wire')
    check(digest(path)==pre['wire'] and room(pre['expected'])==json.loads(path.read_bytes())['max_tokens'],'source')
    wire=json.loads(path.read_bytes())
    packet=read(str(index)+'.npz')
    state=cursor.last[1]['body']
    with np.load(packet,allow_pickle=False) as archive:
        sample={k:archive[k] for k in ('eef','quat','hand','steps','time')}
    note=cursor.evidence(wire,cursor.goal,state,sample)
    check(note is not None,'no eligible reading')
    # Same information, independent world bounds instead of signed overlaps.
    from rua_r07b.spatial import pad_bounds
    pads=pad_bounds(json.loads(str(sample['hand'])))
    absolute=dict(note,columns=['source_call','camera','pixel_u','pixel_v','min_xyz_mm','max_xyz_mm'],
        rows=[row[:4]+(np.array(cursor.regions[row[0]]['visible_region']['inner_world_min_max_m'])*1000
                  ).round(2).tolist() for row in note['rows']],
        meaning='Current finger-pad envelope and PRIOR visible interiors IF unchanged. '
                'World coordinates in mm. Not identity, contact, object extent or proof the scene stayed still.')
    check(absolute['measured_pad_outer_world_mm']==(1000*pads).round(2).tolist(),'geometry')
    return dict(raw=wire,absolute=add(wire,absolute),relative=add(wire,note)), dict(
        tag=tag,turn=t,step=state['steps'],wire=pre['wire'],expected=pre['expected'],ledger=digest(log),
        packet=packet.name,packet_sha=digest(packet),view=note)


def prepare(mode,base):
    options,ref=base
    wire=options[mode]
    with token_batch() as stats:
        n=count(dict(wire,max_tokens=4096))
        wire=dict(wire,max_tokens=room(n))
        audit={}
        check(count(wire,audit,output_limit=room(n),adaptive=True,engine_window=True)==n,'render drift')
    raw=json.dumps(wire).encode()
    if mode=='raw':
        check(sha256(raw).hexdigest()==ref['wire'] and n==ref['expected'],'source bytes')
    else:
        check(dict(wire,messages=wire['messages'][:-1],max_tokens=options['raw']['max_tokens'])==options['raw'],
              'overwrote source')
    return wire,raw,dict(audit,span_batch=stats)


def plan(BASE=BASE,ORDERS=ORDERS,input_at=input_at):
    rows=[]
    for source,order in zip(BASE,ORDERS,strict=True):
        base=input_at(*source)
        for mode in order:
            w,raw,audit=prepare(mode,base)
            rows.append(dict(tag=source[0],turn=source[1],variant=mode,n=audit['expected'],
                             sha=sha256(raw).hexdigest(),source=base[1]['wire']))
    return rows


def run(JOB=JOB,OUT=OUT,BASE=BASE,input_at=input_at,plan=plan):
    JOB.mkdir()
    rev=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    (JOB/'code').write_text(rev+'\n')
    rows=plan()
    check(rows==json.loads((OUT/'plan.json').read_bytes()),'inputs changed')
    with (JOB/'plan.json').open('x') as f:json.dump(rows,f,indent=1)
    for i,row in enumerate(rows):
        folder=JOB/str(i+1)
        folder.mkdir()
        trace=ReadOnly(folder)
        start=monotonic_ns()
        try:
            w,raw,audit=prepare(row['variant'],input_at(*BASE[i//3]))
            with (folder/'1.wire').open('xb') as f:f.write(raw)
            check(digest(folder/'1.wire')==row['sha'] and audit['expected']==row['n'],'unregistered')
            trace.event('preflight',turn=1,wire=row['sha'],parent=row['source'],**audit)
            if w.get('stream'):
                code,body=send(trace,1,raw,float('inf'),timeout=None)
            else:
                code,body=send_http(raw,float('inf'),timeout=None)
            with (folder/'1.response').open('xb') as f:f.write(body)
            check(code==200,'HTTP')
            doc=json.loads(body)
            total=usage(row['n'],doc,output_limit=w['max_tokens'])
            trace.event('charge',turn=1,status=code,usage=doc['usage'],total=total,
                        elapsed=(monotonic_ns()-start)/1e9,sha=digest(folder/'1.response'))
            print(row['tag'],row['variant'],total,[c['function']['name']
                  for c in doc['choices'][0]['message'].get('tool_calls') or []],flush=True)
        finally:
            with (folder/'events.json').open('x') as f:json.dump(trace.events,f,indent=1)


def review(JOB=JOB,OUT=OUT,BASE=BASE,input_at=input_at):
    rows=json.loads((JOB/'plan.json').read_bytes())
    check(rows==json.loads((OUT/'plan.json').read_bytes()),'registration')
    source=[input_at(*q) for q in BASE]
    result=[]
    for i,row in enumerate(rows):
        f=JOB/str(i+1)
        wire=json.loads((f/'1.wire').read_bytes())
        expected=source[i//3][0][row['variant']]
        check(wire==dict(expected,max_tokens=room(row['n'])) and digest(f/'1.wire')==row['sha'],'changed wire')
        ev=json.loads((f/'events.json').read_bytes())
        r=ev[-1]
        doc=json.loads((f/'1.response').read_bytes())
        check(ev[0]['wire']==row['sha'] and r['kind']=='charge' and r['sha']==digest(f/'1.response')
              and usage(row['n'],doc,output_limit=wire['max_tokens'])==r['total'],'response')
        if wire.get('stream'):stream(f,ev)
        c=doc['choices'][0]
        result.append(dict(row,usage=doc['usage'],elapsed_s=r['elapsed'],finish=c['finish_reason'],
                         calls=[t['function'] for t in c['message'].get('tool_calls') or []],
                         text=c['message'].get('content'),response_sha=r['sha']))
    return dict(code=(JOB/'code').read_text().strip(),source=[q[1] for q in source],executed=False,
                trials=result,total_tokens=sum(r['usage']['total_tokens'] for r in result),
                generated=sum(r['usage']['completion_tokens'] for r in result),
                elapsed_s=sum(r['elapsed_s'] for r in result))


def export(JOB=JOB,OUT=OUT,review=review):
    result=review()
    with (OUT/'decisions.json').open('x') as f:json.dump(result,f,indent=1,allow_nan=False)
    with (OUT/'originals.sha256').open('x') as f:
        for p in sorted(JOB.rglob('*')):
            if p.is_file():print(digest(p),' '+str(p.relative_to('runs')),file=f)


if __name__=='__main__':
    if sys.argv[1]=='plan':
        print(json.dumps(plan(),indent=1))
    elif sys.argv[1]=='run':
        run()
    elif sys.argv[1]=='review':
        print(json.dumps(review(),indent=1,allow_nan=False))
    elif sys.argv[1]=='export':
        export()
