"""New isolated deterministic instances. Reuse R06 contrast, never resume a latch."""
import json,sys,subprocess
from pathlib import Path
from hashlib import sha256
from rua_r08.route_probe import Body,Session,config,pins
from rua_r06.quarantine import audit_tail,lines,check
from rua_r05.placement_windows import placement,verify_boxes
from rua_r06.release_boundary_audit import summarize

SOURCE=Path('runs/816015fe3fab4d87ab31b990803ccc16')
MODES={'R08T005':'hand_or_table','R08T006':'supported_open'}

def read(p):
    return lines(next(p.glob('?'*32+'.jsonl'))),lines(p/'control/audit.jsonl')

def parent(p):
    hashes={k:h for h,k in (l.split('  ',1) for l in Path('rua_r08/results/R08S011/originals.sha256').read_text().splitlines())}
    for name in (next(p.glob('?'*32+'.jsonl')).name,'control/audit.jsonl','actual.xml','evaluation/trace.jsonl','evaluation/a11.jsonl'):
        check(sha256((p/name).read_bytes()).hexdigest()==hashes[p.name+'/'+name],name)
    ev,ops=read(p)
    q=audit_tail(ev,ops)
    verify_boxes(p/'actual.xml','R08Z')
    check(ops[-1]['start']==142 and ops[-1]['cmd']==dict(grip=-1,release_continuity='hand_or_table'),'original')
    check(ops[-2]['table_phases']['dispatch_table'] is True,'support')
    check(all(o['receipt']['status']=='segment_finished' and not o['errors'] and not o['error'] for o in ops[1:-1]),'prefix')
    return ev,ops,q

def run(tag):
    mode=MODES[tag]
    p=SOURCE
    ev,ops,_=parent(p)
    index={x['id']:x for x in ev}
    trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=p.name,tag=tag,mode=mode,role='developer',model_calls=0,
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Body(config('R08Z',paced=True))
    try:
        check((b.run/'actual.xml').read_bytes()==(p/'actual.xml').read_bytes(),'xml')
        s=Session(b,'conditional')
        try:
            s.source='replay'
            for i,o in enumerate(ops[1:-1]):
                a=index[index[o['receipt']['execution']]['decision']]['intent']
                check(a['name'] in ('move','gripper','lower_until_support'),'action')
                r=s.actor('prefix-'+str(i),a['name'],a['args'])
                check(r['status']=='motion_completed' and not s.unknown and not s.current()['locked'],'unconfirmed')
                v=lines(b.run/'control/audit.jsonl')[-1]
                check(v['cmd']==o['cmd'] and v['end']==o['end'],'different command')
                check((b.run/'evaluation/trace.jsonl').read_bytes().splitlines()==trace[:o['end']],'physical prefix')
            s.source='deterministic'
            s.event('matched_release_prefix',source=p.name,steps=142,tag=tag)
            r=s.actor('alternative','gripper',dict(command='open',release_control='zero_increment',release_continuity=mode))
            print(tag,r['status'],s.unknown,flush=True)
            if r['status']=='motion_completed' and not s.unknown:
                x=s.current()
                check(not x['locked'] and x['status']=='confirmed' and x['contact_checks']['empty'] is True,'withdraw')
                goal=list(x['eef']);goal[2]+=.10
                r=s.actor('withdraw','move',dict(frame='world',xyz_m=goal,orientation=dict(quat_xyzw=x['quat'])))
                print('withdraw',r['status'],s.unknown,flush=True)
        finally:s.close()
    finally:b.close()

def score(p):
    from rua_r05.exchanges import panda
    original,ops,_=parent(SOURCE)
    e,a=read(p)
    check(e[-1]['kind']=='end','terminal')
    if p!=SOURCE:
        check((p/'evaluation/trace.jsonl').read_bytes().splitlines()[:142]==(SOURCE/'evaluation/trace.jsonl').read_bytes().splitlines()[:142],'prefix')
        check([o['cmd'] for o in a[:9]]==[o['cmd'] for o in ops[:9]],'prefix commands')
        tag,=[x['tag'] for x in e if x['kind']=='matched_release_prefix']
        check(a[9]['cmd']==dict(grip=-1,release_control='zero_increment',release_continuity=MODES[tag]),'alternative')
    unknown=e[-1]['unknown']
    q=audit_tail(e,a) if unknown else None
    if not unknown:panda(e,a)
    rows=lines(p/'evaluation/a11.jsonl')
    i=next(i for i,x in enumerate(rows) if x['terminal'])
    j=next(i for i,x in enumerate(rows) if x['key'][0]==a[9]['receipt']['execution'])
    prefix=rows[i:j]
    check(prefix[-1]['terminal'],'prefix end')
    opening=[x for x in rows[j:] if x['key'][0]==a[9]['receipt']['execution']]
    gap=[dict(index=x['index'],time=x['time'],clearance_mm=x['objects']['19']['clearance']*1000,
              pads=sorted({k[0] for k in x['fingers'] if k[1]==19}),error=x['error'])
         for x in opening if not x['objects']['19']['links']]
    def metrics(rr):
        m=placement(rr,19)
        for k in ('first_high_time_s','dy_since_high_m','tcp_withdrawal_m'):m.pop(k)
        return m
    return dict(boundary=summarize(p),quarantine=q,steps=a[-1]['end'],prefix=metrics(prefix),
        no_links_worker_only=gap,full_confirmed=None if unknown else metrics(rows[i:]))
if __name__=='__main__':
    if sys.argv[1]=='score':print(json.dumps(score(Path(sys.argv[2])),indent=2,allow_nan=False))
    else:run(sys.argv[1])
