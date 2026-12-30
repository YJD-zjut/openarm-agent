"""Fixed last pose vs support-aware descent in an independent matched simulation."""
from pathlib import Path
import sys,json,subprocess,hashlib
from rua_r08.route_probe import Session,Body,config,pins
from rua_r06.quarantine import audit_tail,lines,check
from rua_r05.placement_windows import placement,verify_boxes
from rua_r05.exchanges import panda
from r03d_support import validate

SOURCE=Path('runs/fed2e2452fe945389bc2fb1cc6828979')
def records(p):
    return lines(next(p.glob('?'*32+'.jsonl'))),lines(p/'control/audit.jsonl'),lines(p/'evaluation/a11.jsonl')

def prepare():
    p=SOURCE
    h={k:v for v,k in (l.split('  ',1) for l in Path('rua_r08/results/R08S013/originals.sha256').read_text().splitlines())}
    for file in (next(p.glob('?'*32+'.jsonl')),p/'control/audit.jsonl',p/'evaluation/a11.jsonl',p/'actual.xml',p/'evaluation/trace.jsonl'):
        check(hashlib.sha256(file.read_bytes()).hexdigest()==h[str(file.relative_to('runs'))],'hash')
    ev,ops,a=records(p)
    q=audit_tail(ev,ops)
    verify_boxes(p/'actual.xml','R08Z')
    check(q['prefix_count']==6 and ops[-1]['start']==158 and ops[-1]['receipt']['first']['reason']=='support recontact','first')
    j=next(i for i,r in enumerate(a) if r['key'][0]==q['unknown'])
    check(a[j-1]['terminal'] and all(not o['error'] and not o['errors'] for o in ops[1:-1]),'prefix')
    cmd=ops[-1]['cmd']
    check(set(cmd)=={'xyz','quat'},'goal')
    validate(dict(cmd,until_support=True),dict(eef=a[j-1]['tcp']),a[j-1]['facts'],1)
    pre=a[next(i for i,r in enumerate(a) if r['terminal']):j]
    return ev,ops,q,pre

def run(tag):
    check(tag=='R08T008','tag')
    ev,ops,q,pre=prepare()
    by={x['id']:x for x in ev}
    trace='evaluation/trace.jsonl'
    initial=(SOURCE/trace).read_bytes().splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(role='developer',source=SOURCE.name,tag=tag,model_calls=0,code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Body(config('R08Z',paced=True))
    try:
        check((b.run/'actual.xml').read_bytes()==(SOURCE/'actual.xml').read_bytes(),'xml')
        s=Session(b,'conditional')
        try:
            s.source='replay'
            for i,o in enumerate(ops[1:-1]):
                a=by[by[o['receipt']['execution']]['decision']]['intent']
                check(a['name'] in ('move','lower_until_support','gripper'),'intent')
                r=s.actor('prefix-'+str(i),a['name'],a['args'])
                check(not s.unknown and not s.current()['locked'] and r['status']=='motion_completed','prefix interrupted')
                check(lines(b.run/'control/audit.jsonl')[-1]['cmd']==o['cmd'] and (b.run/trace).read_bytes().splitlines()==initial[:o['end']],'match')
            s.source='deterministic'
            s.event('matched_prefix',source=SOURCE.name,steps=158)
            a=by[by[q['unknown']]['decision']]['intent']
            args=dict(a['args'])
            check(a['name']=='move' and args.pop('frame')=='world' and set(args)=={'xyz_m','yaw_world_rad'},'target')
            r=s.actor('contrast','lower_until_support',args)
            print(r['status'],s.unknown,flush=True)
        finally:s.close()
    finally:b.close()

def score(p):
    _,ops,q,pre=prepare()
    ev,a,x=records(p)
    if ev[-1]['unknown']:audit_tail(ev,a)
    else:panda(ev,a)
    check(a[-1]['start']==158 and a[-1]['cmd']==dict(ops[-1]['cmd'],until_support=True),'changed target')
    trace='evaluation/trace.jsonl'
    check((p/trace).read_bytes().splitlines()[:158]==(SOURCE/trace).read_bytes().splitlines()[:158],'prefix')
    rows=[r for r in x if r['key'][0]==a[-1]['receipt']['execution']]
    m=placement(pre,19)
    for k in ('first_high_time_s','dy_since_high_m','tcp_withdrawal_m'):m.pop(k)
    return dict(run=p.name,source=q,matched_prefix=m,cmd=a[-1]['cmd'],receipt=a[-1]['receipt'],steps=a[-1]['end'],
                table_sample_count=sum(bool(v['objects']['19']['links']) for v in rows),
                last=dict(facts=rows[-1]['facts'],links=rows[-1]['objects']['19']['links'],fingers=rows[-1]['fingers']))
if __name__=='__main__':
    if sys.argv[1]=='score':print(json.dumps(score(Path(sys.argv[2])),indent=2,allow_nan=False))
    else:run(sys.argv[1])
