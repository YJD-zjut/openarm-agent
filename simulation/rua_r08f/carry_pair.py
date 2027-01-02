"""F257-8. New Panda instances, matched physical prefix, no autonomous claim.

All end-of-run evaluation channels stay outside the motion selection path.
"""
from pathlib import Path
from hashlib import sha256
import json,math,os,subprocess,sys
from .episode_check import run_dir
from .upstream.ora.osc_transit import path_deviation
from .release import (ReplaySession,Body,pins,config,verify_boxes,read,lines,
                     check,audit_tail,placement,panda,TRACE)


class Level(Body):
    worker_flags=('--r06-steady','--r08f-ora-level')


CASES={'R08F257':Body,'R08F258':Level}
HELD=dict(empty=False,supported=False,opposed_recent=True)


def parent():
    root=run_dir('SF253')
    hashes={k:h for h,k in (l.split('  ',1) for l in
            Path('rua_r08f/F253/originals.sha256').read_text().splitlines())}
    for name in (next(root.glob('?'*32+'.jsonl')).name,'actual.xml','control/audit.jsonl',TRACE):
        check(sha256((root/name).read_bytes()).hexdigest()==hashes[root.name+'/'+name],name)
    e,a=read(root)
    verify_boxes(root/'actual.xml','R08Z')
    q=audit_tail(e,a)
    check(q['prefix_count']==4 and len(a)==6 and a[-1]['start']==79 and
          a[-1]['cmd']['xyz']==[-.105,.149,.03] and a[-1]['cmd']['until_support'] is True and
          q['unknown']==a[-1]['receipt']['execution'],'intervention')
    return root,{x['id']:x for x in e},a


def replay_prefix(s,root,by,a,*,expected=HELD,allowed=('move','gripper')):
    trace=(root/TRACE).read_bytes().splitlines()
    check((s.arm.run/'actual.xml').read_bytes()==(root/'actual.xml').read_bytes(),'xml')
    s.source='replay'
    for i,o in enumerate(a[1:-1]):
        k=o['receipt']['execution']
        intent=by[by[k]['decision']]['intent']
        check(o['receipt']['status']=='segment_finished' and not o['error'] and not o['errors'],'receipt')
        check(intent['name'] in allowed,'prefix type')
        result=s.actor('prefix-'+str(i),intent['name'],intent['args'])
        check(result['status']=='motion_completed' and not s.unknown and not s.current()['locked'],'prefix')
        check(lines(s.arm.run/'control/audit.jsonl')[-1]['cmd']==o['cmd'],'command')
        check((s.arm.run/TRACE).read_bytes().splitlines()==trace[:o['end']],'physics')
    s.source='deterministic'
    check(s.current()['contact_checks']==expected,'unmatched final contact state')


def relocate(s,xy):
    def step(label,name,**args):
        r=s.actor(label,name,args)
        print(label,r['status'],r.get('reason'),s.unknown,flush=True)
        if r['status']!='motion_completed' or s.unknown:return False
        x=s.current()
        return not x['locked'] and x['status']=='confirmed'
    high=[*xy,float(s.current()['eef'][2])]
    if not step('transfer','move',frame='world',xyz_m=high,yaw_world_rad=0.):return
    x=s.current()
    if x['contact_checks']!=HELD:return
    if not step('place','lower_until_support',xyz_m=[*x['eef'][:2],.020]):return
    x=s.current()
    if x['contact_checks']['supported'] is not True or x['contact_checks']['empty'] is not False:return
    if not step('open','gripper',command='open',drive_steps=15,release_continuity='hand_or_table'):return
    x=s.current()
    if x['contact_checks']['empty'] is not True:return
    goal=list(x['eef'])
    goal[2]+=.10
    step('withdraw','move',frame='world',xyz_m=goal,orientation=dict(quat_xyzw=x['quat']))


def run(tag):
    check(os.environ.get('EVORUA_R08F_LOADS')=='by-slot','load mode')
    body=CASES[tag]
    root,by,a=parent()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,model_calls=0,tag=tag,role='developer',
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=body(config('R08Z',paced=True))
    try:
        s=ReplaySession(b,'conditional')
        try:
            replay_prefix(s,root,by,a)
            s.event('matched_carry_prefix',source=root.name,steps=79,tag=tag)
            relocate(s,a[-1]['cmd']['xyz'][:2])
        finally:
            s.close()
    finally:
        b.close()
    return b.run


def score(p):
    root,_,reference=parent()
    e,a=read(p)
    check(e[-1]['kind']=='end','end')
    trace=(p/TRACE).read_bytes().splitlines(keepends=True)
    check(len(trace)==a[-1]['end'] and trace[:79]==
          (root/TRACE).read_bytes().splitlines(keepends=True)[:79],'trace')
    check([o['cmd'] for o in a[:5]]==[o['cmd'] for o in reference[:5]],'prefix commands')
    tag,=[x['tag'] for x in e if x['kind']=='matched_carry_prefix']
    q=audit_tail(e,a) if e[-1]['unknown'] else None
    if not q:panda(e,a)
    closed=a[:-1] if q else a
    rows=lines(p/'evaluation/a11.jsonl')
    valid={op['receipt']['execution'] for op in closed}
    rows=[r for r in rows if r['key'][0] in valid]
    rows=rows[next(i for i,r in enumerate(rows) if r['terminal']):]
    check(rows[-1]['terminal'] and rows[-1]['key'][0]==closed[-1]['receipt']['execution'],'boundary')
    op=a[5]
    clock=lines(p/'clock.jsonl')
    ref=[r for r in clock if r['kind']=='ora_level']
    key=op['receipt']['execution']
    check([r['execution'] for r in ref]==([key] if CASES[tag] is Level else []),'wrong controller')
    # A deterministic control need not request a new image. Use the actual
    # controller-clock sample at dispatch, keeping solved TCP samples separate.
    start,=[r['eef'] for r in clock if r['kind']=='sample' and r['step']==79]
    goal=op['cmd']['xyz']
    check(goal==[*reference[-1]['cmd']['xyz'][:2],start[2]] and 'until_support' not in op['cmd'],'contrast')
    transfer=None
    if key in valid:
        moving=[r for r in rows if r['key'][0]==key]
        track=[r['tcp'] for r in moving]
        transfer=dict(start_controller_eef=start,steps=op['end']-op['start'],samples=len(track),
            tcp_max_deviation_mm=path_deviation([start,*track,goal])*1000,
            max_abs_dz_mm=max(abs(x[2]-start[2]) for x in track)*1000,
            end_error_mm=math.dist(goal,track[-1])*1000,
            min_clearance_mm=min(r['objects']['19']['clearance'] for r in moving)*1000,
            contact_samples=sum(bool(r['objects']['19']['links']) for r in moving),
            lost_opposition_samples=sum(not r['facts']['opposed_recent'] for r in moving))
    return dict(run=p.name,tag=tag,source=root.name,trace_through_79=sha256(b''.join(trace[:79])).hexdigest(),
        quarantine=q,level=transfer,reference=ref,confirmed_steps=closed[-1]['end'],
        confirmed=placement(rows,19),last_fingers=rows[-1]['fingers'],
        yellow_end=rows[-1]['objects']['19']['xyz'],last_tcp=rows[-1]['tcp'],
        blue_drift_mm=max(math.dist(rows[0]['objects']['21']['xyz'],r['objects']['21']['xyz']) for r in rows)*1000,
        actions=[dict(action=o['action'],cmd=o['cmd'],steps=[o['start'],o['end']],
                 status=o['receipt']['status'],first=o['receipt']['first'],error=o['error']) for o in a[5:]],
        elapsed_s=(e[-1]['wall_ns']-next(x['wall_ns'] for x in e if 'wall_ns'in x))/1e9)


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
