"""New read-only decisions at archived successful, missed or pending boundaries.
NO policy session, actuator, dispatcher, automatic follow-ups, or evaluator inputs.
"""
from pathlib import Path
from hashlib import sha256
from time import monotonic_ns
import json, os, subprocess, sys
from .ledger import digest, stream
from .episode_check import run_dir
from .revision import ReadOnly, send
from .receipt_view import layout,unpack,pack
from r01_v2_agent import send_http
from r01_v2_count import token_batch,count,usage
from rua_r06.reconcile import check,lines

CASES=[
 ('SF024',61,'original'), ('SF024',61,'near'),('SF024',61,'tail'),
 ('SF024',55,'tail'), ('SF024',55,'original'),('SF024',55,'near'),
 ('S015',45,'near'),('S015',45,'tail'),('S015',45,'original'),
]
SOURCE={'SF024':'rua_r08f/F024','S015':'rua_r08/results/R08S015'}


def restored(w,mode,refs):
    ms=w['messages'][:]
    packet=ms.pop(3 if mode=='near' else -1)
    fields=unpack(packet)
    check(tuple(fields)==refs,'field order')
    head,sep,part=ms[2]['content'].partition('record. ')
    rec,end=json.JSONDecoder().raw_decode(part)
    for r in rec:
        if r['index'] in fields:
            check('historical_boundary_only' not in r,'duplicate')
            r['historical_boundary_only']=fields[r['index']]
    ms[2]=dict(ms[2],content=head+sep+pack(rec)+part[end:])
    return dict(w,messages=ms)


def inputs(tag,t):
    d=run_dir(tag)
    manifest=Path(SOURCE[tag])/'originals.sha256'
    hashes={k:h for h,k in (l.split('  ',1) for l in manifest.read_text().splitlines())}
    p=d/f'{t}.wire'
    check(digest(p)==hashes[d.name+'/'+p.name],'not original wire')
    log=next(d.glob('?'*32+'.jsonl'))
    check(digest(log)==hashes[d.name+'/'+log.name],'not original ledger')
    ev=lines(log)
    check(ev[-1]['kind']=='end' and not ev[-1]['unknown'],'unconfirmed source')
    pre,=[v for v in ev if v['kind']=='preflight' and v['turn']==t]
    q=[v for v in ev if v['kind']=='charge' and v['turn']==t]
    check(pre['wire']==digest(p) and len(q)==1,'unsealed request')
    wire=json.loads(p.read_bytes())
    check(wire['model']=='qwen4' and wire['reasoning_effort']=='low' and wire['temperature']==0,'model')
    choices={'original':wire}
    for mode in ('near','tail'):
        one,refs=layout(wire,mode)
        check(refs and restored(one,mode,refs)==wire,'not reversible')
        choices[mode]=one
    check(choices['near']['messages'][3]==choices['tail']['messages'][-1],'not matched')
    return choices,pre,refs


def run(index):
    tag,t,mode=CASES[index-25]
    folder=Path('runs/r08-jobs')/('R08F%03d'%index)
    folder.mkdir()
    trace=ReadOnly(folder)
    started=monotonic_ns()
    try:
        choices,pre,refs=inputs(tag,t)
        wire=choices[mode]
        raw=json.dumps(wire).encode()
        audit={}
        with token_batch() as batch:
            n=count(wire,audit,output_limit=wire['max_tokens'],adaptive=True,engine_window=True)
        if mode=='original':
            check(sha256(raw).hexdigest()==pre['wire'] and n==pre['expected'],'original bytes')
        with (folder/'1.wire').open('xb') as f:f.write(raw)
        trace.event('preflight',turn=1,parent=tag,parent_turn=t,parent_sha=pre['wire'],
                    wire=digest(folder/'1.wire'),indices=refs,mode=mode,span_batch=batch,**audit)
        if wire.get('stream'):
            status,body=send(trace,1,raw,float('inf'),timeout=None)
        else:
            status,body=send_http(raw,float('inf'),timeout=None)
        with (folder/'1.response').open('xb') as f:f.write(body)
        check(status==200,'HTTP')
        doc=json.loads(body)
        charge=usage(n,doc,output_limit=wire['max_tokens'])
        trace.event('charge',turn=1,total=charge,sha=digest(folder/'1.response'),status=status,usage=doc['usage'])
        m=doc['choices'][0]['message']
        report=dict(case=index,source=tag,turn=t,mode=mode,
                    tools=[q['function']['name'] for q in m.get('tool_calls') or []],
                    finish=doc['choices'][0]['finish_reason'],total=charge,
                    generated=doc['usage']['completion_tokens'],elapsed_s=(monotonic_ns()-started)/1e9,
                    executed=False)
        (folder/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        print(report,flush=True)
    finally:
        with (folder/'events.json').open('x') as f:json.dump(trace.events,f,indent=2)


def review():
    rows=[]
    for i,(tag,t,mode) in enumerate(CASES,25):
        folder=Path('runs/r08-jobs')/('R08F%03d'%i)
        item=json.loads((folder/'result.json').read_bytes())
        wire=json.loads((folder/'1.wire').read_bytes())
        ev=json.loads((folder/'events.json').read_bytes())
        choices,pre,refs=inputs(tag,t)
        check(wire==choices[mode] and ev[0]['parent_sha']==pre['wire'] and
              ev[0]['wire']==digest(folder/'1.wire') and ev[-1]['sha']==digest(folder/'1.response'),'association')
        response=json.loads((folder/'1.response').read_bytes())
        check(usage(ev[0]['expected'],response,output_limit=wire['max_tokens'])==item['total'],'charge')
        if wire.get('stream'):stream(folder,ev)
        msg=response['choices'][0]['message']
        rows.append(dict(item,source_sha=pre['wire'],indices=refs,
                    calls=[c['function']for c in msg.get('tool_calls')or[]],text=msg.get('content'),
                    usage=response['usage'],timings=response['timings'],
                    files={p.name:digest(p) for p in folder.iterdir()}))
    print(json.dumps(rows,indent=1,allow_nan=False))


if __name__=='__main__':
    if sys.argv[1]=='review':review()
    else:
        check(sys.argv[1]=='run' and sys.argv[2]==subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'code')
        folder=Path('runs/r08-jobs/R08F-probe-25')
        folder.mkdir()
        (folder/'code').write_text(sys.argv[2]+'\n')
        for j in range(25,25+len(CASES)):run(j)
