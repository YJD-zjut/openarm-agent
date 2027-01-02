"""F299. Change only jaw target progression relative to the F297 branch.

Start a new instance, reuse only verified intents. Never ask to open if the
current state has no table support, never carry on after uncertain execution.
"""
from pathlib import Path
from hashlib import sha256
import json,os,subprocess
import numpy as np
from .opening_pair import (KNOWN,Full,ReplaySession,pins,config,read,check,lines,
                            replay_prefix,TRACE,panda,audit_tail,placement,opening,parent)
from .pad_audit import closure


class Ramped(Full):
    worker_flags=Full.worker_flags+('--r08f-ora-ramp',)


def plan():
    root,by,a=parent('R08F297')
    tasks=[]
    for j,op in enumerate(a[2:-1],2):
        check(op['receipt']['status']=='segment_finished' and not op['error'],'unknown')
        act=by[by[op['receipt']['execution']]['decision']]['intent']
        check(act['name']==('gripper','move','move','lower_until_support')[j-2],'prefix action')
        tasks.append((act['name'],act['args']))
    alt=dict(command='open',drive_steps=15,release_continuity='hand_or_table')
    check(tasks[0][1]==dict(command='close') and a[-1]['cmd']['release_control']=='zero_increment'
          and 'release_control' not in alt,'release')
    return root,by,a,tasks,alt


def move(s,actions,alt):
    def attempt(label,name,args):
        v=s.actor(label,name,args)
        print(label,v['status'],v.get('reason'),s.unknown,flush=True)
        if v['status']!='motion_completed' or s.unknown:return False
        x=s.current()
        return not x['locked'] and x['status']=='confirmed'
    for i,(name,args) in enumerate(actions):
        if not attempt('matched-intent-'+str(i),name,args):return
        facts=s.current()['contact_checks']
        if not facts['opposed_recent']:return
        if i in (1,2) and facts['supported']:return
    if s.current()['contact_checks']!=KNOWN:return
    if not attempt('held-release','gripper',alt):return
    x=s.current()
    if not x['contact_checks']['empty']:return
    xyz=list(x['eef'])
    xyz[2]+=.1
    attempt('withdraw','move',dict(frame='world',xyz_m=xyz,orientation=dict(quat_xyzw=x['quat'])))


def run(job):
    tag=job.name
    check(tag=='R08F299' and os.environ.get('EVORUA_R08F_LOADS')=='by-slot','job')
    root,by,a,tasks,alt=plan()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(tag=tag,source=root.name,model_calls=0,role='developer',
            code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Ramped(config('R08Z',paced=True))
    try:
        s=ReplaySession(b,'conditional')
        try:
            replay_prefix(s,root,by,a[:3],allowed=('move',),
                          expected=dict(empty=True,supported=False,opposed_recent=False))
            s.event('before_first_close',source=root.name,steps=40,tag=tag)
            move(s,tasks,alt)
        finally:s.close()
    finally:b.close()
    return b.run


def ramp_records(p,ops):
    clock=lines(p/'clock.jsonl')
    rows=lines(p/'evaluation/a11.jsonl')
    out=[]
    for op in ops:
        group=[v for v in clock if v['kind']=='ora_ramp' and v['execution']==op['receipt']['execution']]
        raw=[v for v in rows if v['key'][0]==op['receipt']['execution'] and not v['terminal']]
        check([v['step'] for v in group]==list(range(op['start']+1,op['end']+1))
              and len(raw)==25*len(group),'ramp timing')
        ticks=np.array([v['ctrl'][-2:] for v in raw])
        check(np.max(abs(ticks.sum(axis=1)))<1e-10 and np.max(abs(np.diff(ticks[:,0])))<=.00020000001
              and np.allclose(ticks[24::25,0],[v['jaw']['end_target_m'] for v in group],
                              rtol=0,atol=1e-10),'driver trace')
        out.append(dict(action=op['action'],steps=[op['start'],op['end']],cmd=op['cmd'],
                    status=op['receipt']['status'],error=op['error'],samples=len(raw),
                    peak_lag_each_mm=(1000*np.max([v['jaw']['max_offset_m'] for v in group],axis=0)).tolist(),
                    limited=sum(v['jaw']['limited'] for v in group),
                    final_target_mm=1000*ticks[-1,0]))
    return out


def score(p):
    root,_,a,_,alt=plan()
    e,ops=read(p)
    check(e[-1]['kind']=='end' and len(ops)<=8,'accounting')
    trace=(p/TRACE).read_bytes().splitlines(keepends=True)
    check(trace[:40]==(root/TRACE).read_bytes().splitlines(keepends=True)[:40] and
          len(trace)==ops[-1]['end'] and ops[1]['cmd']==a[1]['cmd'],'prefix')
    quarantine=audit_tail(e,ops) if e[-1]['unknown'] else None
    if not quarantine:panda(e,ops)
    verified=ops[:-1] if quarantine else ops
    keys={op['receipt']['execution'] for op in verified}
    rows=[r for r in lines(p/'evaluation/a11.jsonl') if r['key'][0] in keys]
    rows=rows[next(i for i,r in enumerate(rows) if r['terminal']):]
    check(rows[-1]['terminal'],'terminal')
    for op in ops:
        if op['action']=='release':
            check(op['cmd']==dict(drive_steps=alt['drive_steps'],grip=-1,release_continuity='hand_or_table'),
                  'different opening')
    return dict(source=root.name,run=p.name,role='developer',model_calls=0,quarantine=quarantine,
        trace_through_40=sha256(b''.join(trace[:40])).hexdigest(),locked=e[-1]['locked'],
        actions=ramp_records(p,ops[2:]),last_tcp=rows[-1]['tcp'],last_fingers=rows[-1]['fingers'],
        confirmed=placement(rows,19),blue_drift_mm=max(np.linalg.norm(np.subtract(
            x['objects']['21']['xyz'],rows[0]['objects']['21']['xyz']))*1000 for x in rows),
        closed=[closure(op,rows) for op in verified if op['action']=='close' and not op['error']],
        opening=[opening(p,op) for op in ops if op['action']=='release'],
        scope='Same world_delta intent may imply different absolute poses after the intervention. '
              'No placement claim from a worker-only suffix.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    report=score(run(job))
    with (job/'report.json').open('x') as f:json.dump(report,f,indent=1,allow_nan=False)
