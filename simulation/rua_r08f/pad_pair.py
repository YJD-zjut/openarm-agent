"""F294, matched branch before SF286's second move. Closure only."""
from pathlib import Path
from hashlib import sha256
import json,os,subprocess
from .descent_pair import (Full,ReplaySession,pins,config,verify_boxes,check,audit_tail,
                           lines,read,panda,run_dir,replay_prefix,TRACE)
from .pad_audit import source,closure,wire


def parent():
    root=run_dir('SF286')
    old,f,e,a=source('SF286')
    for k in ('actual.xml','source.xml',TRACE):f(k)
    verify_boxes(root/'actual.xml','R08Z')
    q=audit_tail(e,a)
    check(q['prefix_count']==3 and len(a)==5 and q['unknown']==a[4]['receipt']['execution']
          and a[1]['end']==34 and a[3]['end']==61,'source')
    by={x['id']:x for x in e}
    close=by[by[a[3]['receipt']['execution']]['decision']]['intent']
    check(close['name']=='gripper' and close['args']==dict(command='close'),'closure')
    p2=wire(f,e,9)
    p3=wire(f,e,10)
    check(p2['state']==p3['state'] and p2['snapshot']==p3['snapshot']
          and p2['ref']=='p2' and p3['ref']=='p3' and p3['prediction']['target']==a[2]['cmd']
          and p2['args']==dict(p3['args'],xyz_m=[*p3['args']['xyz_m'][:2],.035]),'plans')
    return root,by,a[:3],p2,close['args'],old['closures'][0]


def run(job):
    tag=job.name
    check(tag=='R08F294' and os.environ.get('EVORUA_R08F_LOADS')=='by-slot','tag')
    root,by,ops,alternative,cmd,old=parent()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,model_calls=0,tag=tag,role='developer',
                  code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Full(config('R08Z',paced=True))
    try:
        s=ReplaySession(b,'conditional')
        try:
            replay_prefix(s,root,by,ops,allowed=('move',),
                          expected=dict(empty=True,supported=False,opposed_recent=False))
            s.event('matched_previews',source=root.name,steps=34,ref=alternative['ref'])
            status=s.actor('alternative','move',alternative['args'])
            print('alternative',status['status'],s.unknown,flush=True)
            if status['status']=='motion_completed' and not s.unknown and not s.current()['locked']:
                check(lines(b.run/'control/audit.jsonl')[-1]['cmd']==alternative['prediction']['target'],'target')
                status=s.actor('close','gripper',cmd)
                print('close',status['status'],s.unknown,flush=True)
        finally:
            s.close()
    finally:
        b.close()
    return score(b.run)


def score(p):
    root,_,ops,alternative,cmd,old=parent()
    events,a=read(p)
    check(events[-1]['kind']=='end','open')
    q=audit_tail(events,a) if events[-1]['unknown'] else None
    if not q:panda(events,a)
    raw=(p/TRACE).read_bytes().splitlines(keepends=True)
    check(raw[:34]==(root/TRACE).read_bytes().splitlines(keepends=True)[:34],'prefix')
    check([x['action'] for x in a]==['reset','move','move','close'][:len(a)]
          and len(a)<=4 and a[1]['cmd']==ops[1]['cmd'],'branch')
    if len(a)>2:check(a[2]['cmd']==alternative['prediction']['target'],'alternative')
    after=None
    if len(a)==4 and not q and not a[-1]['error']:
        check(a[-1]['cmd']==dict(grip=1),'different closure')
        after=closure(a[-1],lines(p/'evaluation/a11.jsonl'))
    return dict(run=p.name,source=root.name,model_calls=0,confirmed_prefix_steps=34,
                trace_prefix=sha256(b''.join(raw[:34])).hexdigest(),locked=events[-1]['locked'],
                quarantine=q,before=old,alternative=after,
                branch=[dict(action=x['action'],cmd=x['cmd'],start=x['start'],end=x['end'],
                    receipt=x['receipt'],error=x['error']) for x in a[2:]],
                scope='Alternative preview, same close, developer branch. No lift, no live plan changes.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    result=run(job)
    with (job/'report.json').open('x') as f:json.dump(result,f,indent=1,allow_nan=False)
