"""Controlled alternative release from a confirmed preceding landing. No policy."""
from hashlib import sha256
from pathlib import Path
import gzip,json,math,os,subprocess,sys
from .carry_pair import (Body,ReplaySession,pins,config,verify_boxes,lines,read,check,
                         audit_tail,panda,placement,TRACE,run_dir,replay_prefix)
from .release import LOAD
from .descent_pair import Full
from .approach_review import sealed


class Hold(Body):
    worker_flags=('--r06-steady','--r08f-ora-hold')


CASES={
    'R08F297':(Full,dict(drive_steps=15,release_continuity='hand_or_table')),
    'R08F263':(Hold,dict(drive_steps=15,release_continuity='hand_or_table')),
    'R08F264':(Body,dict(drive_steps=15,release_continuity='supported_open',release_control='zero_increment')),
}
KNOWN=dict(empty=False,supported=True,opposed_recent=True)


def parent(tag=None):
    current=tag=='R08F297'
    source='SF295' if current else 'SF261'
    root=run_dir(source)
    fixed=sealed(root,Path('rua_r08f')/source[1:])
    for name in (next(root.glob('?'*32+'.jsonl')).name,'actual.xml','control/audit.jsonl',
                 'evaluation/a11.jsonl',TRACE,LOAD):fixed(name)
    ev,ops=read(root)
    verify_boxes(root/'actual.xml','R08Z')
    q=audit_tail(ev,ops)
    expected=dict(grip=-1,release_continuity='hand_or_table')
    if current:expected.update(release_control='zero_increment')
    check((q['prefix_count'],len(ops),ops[-1]['start'])==((5,7,124) if current else (6,8,134)) and
          q['unknown']==ops[-1]['receipt']['execution'] and
          ops[-1]['cmd']==expected and
          q['reported']['reported_first']=='release support lost' and
          all(ops[-2]['table_phases'][k] is True for k in ('terminal_position','dispatch_table')),
          'source boundary')
    return root,{x['id']:x for x in ev},ops


def run(tag):
    check(os.environ.get('EVORUA_R08F_LOADS')=='by-slot','load mode')
    body,alternative=CASES[tag]
    root,by,a=parent(tag)
    check(dict(grip=-1,**alternative)!=a[-1]['cmd'],'no retry')
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,model_calls=0,tag=tag,role='developer',
            code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=body(config('R08Z',paced=True))
    try:
        s=ReplaySession(b,'conditional')
        try:
            replay_prefix(s,root,by,a,expected=KNOWN,allowed=('move','gripper','lower_until_support'))
            before=lines(b.run/'control/audit.jsonl')[-1]['table_phases']
            check(before==a[-2]['table_phases'] and before['dispatch_table'] is True,'landing')
            s.event('matched_landing',steps=a[-1]['start'],source=root.name,tag=tag,config=alternative)
            r=s.actor('alternative','gripper',dict(command='open',**alternative))
            print('open',r['status'],r.get('reason'),s.unknown,flush=True)
            if r['status']=='motion_completed' and not s.unknown:
                x=s.current()
                if not x['locked'] and x['status']=='confirmed' and x['contact_checks']['empty'] is True:
                    xyz=list(x['eef'])
                    xyz[2]+=.10
                    r=s.actor('withdraw','move',dict(frame='world',xyz_m=xyz,
                              orientation=dict(quat_xyzw=x['quat'])))
                    print('withdraw',r['status'],r.get('reason'),s.unknown,flush=True)
        finally:
            s.close()
    finally:
        b.close()
    return b.run


def opening(p,op):
    # Independent physical readback only. Not an observation, reward or stall detector.
    key=op['receipt']['execution']
    start,end=op['start'],op['end']
    with gzip.open(p/LOAD) as f:
        load=list(map(json.loads,f))[start*25:end*25]
    rows=[v for v in lines(p/'evaluation/a11.jsonl') if v['key'][0]==key]
    check(rows[-1]['terminal'] and len(rows)==len(load)+1 and
          all(abs(r['time']-s['solve_s'])<1e-8 and s['target']=='19'
              for r,s in zip(rows[:-1],load,strict=True)),'timing')
    one=[]
    for r,s in zip(rows[:-1],load,strict=True):
        table=1 in r['objects']['19']['links']
        pad={g for g,body,ok in r['fingers'] if body==19 and ok}
        from r01_a11_guard import SIDE
        sides={SIDE[g] for g in pad}
        if not table and len(sides)!=2:
            one.append(dict(index=r['index'],solve=s['solve_s'],error=r['error'],
                  fingers=r['fingers'],clearance_mm=r['objects']['19']['clearance']*1000,
                  solver_contacts=len(s['contacts'])))
    return dict(cmd=op['cmd'],reported_first=op['receipt']['first'],status=op['receipt']['status'],
        scope='worker observations only, no verified execution inferred',
        steps=[start,end],solves=len(load),neither_opposed_nor_table=one,
        contact_free_solves=sum(not s['contacts'] for s in load),
        max_clearance_mm=max(r['objects']['19']['clearance'] for r in rows)*1000,
        tcp_peak_shift_mm=max(math.dist(r['tcp'],rows[0]['tcp']) for r in rows)*1000,
        terminal_links=rows[-1]['objects']['19']['links'],terminal_fingers=rows[-1]['fingers'])


def score(p):
    ev,ops=read(p)
    check(ev[-1]['kind']=='end','end')
    tag,=[x['tag'] for x in ev if x['kind']=='matched_landing']
    root,_,old=parent(tag)
    n=old[-1]['start']
    count=len(old)-1
    body,alternative=CASES[tag]
    trace=(p/TRACE).read_bytes().splitlines(keepends=True)
    check(len(trace)==ops[-1]['end'] and trace[:n]==
          (root/TRACE).read_bytes().splitlines(keepends=True)[:n],'prefix')
    check([o['cmd'] for o in ops[:count]]==[o['cmd'] for o in old[:count]],'commands')
    q=audit_tail(ev,ops) if ev[-1]['unknown'] else None
    if not q:panda(ev,ops)
    verified={o['receipt']['execution'] for o in (ops[:-1] if q else ops)}
    rows=[v for v in lines(p/'evaluation/a11.jsonl') if v['key'][0] in verified]
    rows=rows[next(i for i,x in enumerate(rows) if x['terminal']):]
    check(rows[-1]['terminal'],'last confirmed')
    hold=[x for x in lines(p/'clock.jsonl') if x['kind']=='ora_hold']
    if len(ops)>count:
        check(ops[count]['cmd']==dict(grip=-1,**alternative),'different command')
        check([v['execution'] for v in hold]==([ops[count]['receipt']['execution']] if body in (Hold,Full) else []),
              'wrong control')
    return dict(run=p.name,source=root.name,tag=tag,**{'through'+str(n):sha256(b''.join(trace[:n])).hexdigest()},
        quarantine=q,actual_steps=ops[-1]['end'],reference=hold,
        source_diagnostics=opening(root,old[-1]),alternative=opening(p,ops[count]) if len(ops)>count else None,
        confirmed=placement(rows,19),last_tcp=rows[-1]['tcp'],last_fingers=rows[-1]['fingers'])


if __name__=='__main__':
    if sys.argv[1]=='score':
        print(json.dumps(score(Path(sys.argv[2])),indent=2,allow_nan=False))
    else:
        job=Path(os.environ['R04_OUTPUT'])
        check(job.name==sys.argv[1] and not (job/'report.json').exists(),'job')
        result=score(run(job.name))
        with (job/'report.json').open('x') as dest:
            json.dump(result,dest,indent=2,allow_nan=False)
            dest.write('\n')
