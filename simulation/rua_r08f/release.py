"""R08-F paired diagnostic. New process/scene, only reproduce confirmed prefix."""
from pathlib import Path
from hashlib import sha256
import gzip, json, os, subprocess, sys
from rua_r08.release_pair import (Body, Session, pins, config, verify_boxes, read, lines,
                                  check, audit_tail, placement, summarize)
from rua_r08f.witness import TRACE, LOAD
from rua_r05.exchanges import panda
from rua_r05.world_delta import WorldDeltaMixin


class ReplaySession(WorldDeltaMixin, Session):
    """Match the source frame resolver, without converting/replacing model intents."""

SOURCE = Path("runs/a72e60fe95e44ab38bdad827691b062a")
ORIGINAL = dict(grip=-1,drive_steps=14,release_continuity="hand_or_table")


OPTIONS = {
    'R08F004': dict(release_control='zero_increment',release_continuity='hand_or_table'),
    'R08F005': dict(stabilize_release=True,release_continuity='hand_or_table'),
    'R08F006': dict(release_control='zero_increment',release_continuity='supported_open'),
}


def parent():
    hashes = {k:h for h,k in (l.split('  ',1) for l in Path(
        'rua_r08f/F002/originals.sha256').read_text().splitlines())}
    for name in (next(SOURCE.glob('?'*32+'.jsonl')).name,'actual.xml','control/audit.jsonl',
                 'evaluation/a11.jsonl',TRACE,LOAD):
        check(sha256((SOURCE/name).read_bytes()).hexdigest()==hashes[SOURCE.name+'/'+name],name)
    e, a = read(SOURCE)
    verify_boxes(SOURCE/'actual.xml', 'R08Z')
    q=audit_tail(e,a)
    check(q['prefix_count']==6 and a[-1]['cmd']==ORIGINAL and a[-1]['start']==151,'intervention')
    check(a[-2]['table_phases']['dispatch_table'] is True,'support')
    return {x['id']:x for x in e}, a


def run(tag):
    check(os.environ.get('EVORUA_R08F_LOADS')=='by-slot','load mode')
    mode=OPTIONS[tag]
    by, a = parent()
    trace=(SOURCE/TRACE).read_bytes().splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=SOURCE.name,tag=tag,model_calls=0,role='developer',
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()), f)
    b=Body(config('R08Z',paced=True))
    try:
        check((b.run/'actual.xml').read_bytes()==(SOURCE/'actual.xml').read_bytes(),'xml')
        s=ReplaySession(b,'conditional')
        try:
            s.source='replay'
            for i,o in enumerate(a[1:-1]):
                k=o['receipt']['execution']
                intent=by[by[k]['decision']]['intent']
                check(o['receipt']['status']=='segment_finished' and not o['error'] and not o['errors'],'receipt')
                check(intent['name'] in ('move','gripper','lower_until_support'),'prefix type')
                result=s.actor('prefix-'+str(i),intent['name'],intent['args'])
                check(result['status']=='motion_completed' and not s.unknown and not s.current()['locked'],'prefix')
                check(lines(b.run/'control/audit.jsonl')[-1]['cmd']==o['cmd'],'command')
                check((b.run/TRACE).read_bytes().splitlines()==trace[:o['end']],'physics')
            s.source='deterministic'
            s.event('matched_release_prefix',source=SOURCE.name,steps=a[-1]['start'],tag=tag)
            r=s.actor('alternative','gripper',dict(command='open',drive_steps=14,**mode))
            print('alternate',r['status'],s.unknown,flush=True)
            if r['status']=='motion_completed' and not s.unknown:
                x=s.current()
                check(not x['locked'] and x['status']=='confirmed' and x['contact_checks']['empty'] is True,'withdraw')
                goal=list(x['eef']);goal[2]+=.10
                r=s.actor('withdraw','move',dict(frame='world',xyz_m=goal,orientation=dict(quat_xyzw=x['quat'])))
                print('withdraw',r['status'],s.unknown,flush=True)
        finally:
            s.close()
    finally:
        b.close()
    return b.run


def score(p):
    _, reference = parent()
    e, a = read(p)
    check(e[-1]['kind']=='end','end')
    if p!=SOURCE:
        check((p/TRACE).read_bytes().splitlines()[:151]==(SOURCE/TRACE).read_bytes().splitlines()[:151],'trace')
        check([o['cmd'] for o in a[:7]]==[o['cmd'] for o in reference[:7]],'prefix commands')
        tag,=[x['tag'] for x in e if x['kind']=='matched_release_prefix']
        check(a[7]['cmd']==dict(grip=-1,drive_steps=14,**OPTIONS[tag]),'intervention')
    q=audit_tail(e,a) if e[-1]['unknown'] else None
    if not q:panda(e,a)
    rows=lines(p/'evaluation/a11.jsonl')
    i=next(i for i,r in enumerate(rows) if r['terminal'])
    j=next(i for i,r in enumerate(rows) if r['key'][0]==a[7]['receipt']['execution'])
    opening=[r for r in rows[j:] if r['key'][0]==a[7]['receipt']['execution']]
    no_links=[r for r in opening if not r['objects']['19']['links']]
    unsupported=[r['index'] for r in no_links if not any(b==19 for _,b,_ in r['fingers'])]
    with gzip.open(p/LOAD) as src:
        loads=list(map(json.loads,src))[151*25:a[7]['end']*25]
    check(len(loads)==(a[7]['end']-151)*25,'solve clock')
    return dict(boundary=summarize(p),quarantine=q,steps=a[-1]['end'],
        prefix=placement(rows[i:j],19),full_confirmed=None if q else placement(rows[i:],19),
        worker_open=dict(no_table_rows=len(no_links),no_finger_no_table=unsupported,
            peak_clearance_mm=max(r['objects']['19']['clearance'] for r in opening)*1000,
            zero_contact_solves=sum(not x['contacts'] for x in loads),
            max_abs_balance_N=max(abs(x['balance_N']) for x in loads)))


if __name__=='__main__':
    if sys.argv[1]=='score':
        print(json.dumps(score(Path(sys.argv[2])),indent=2,allow_nan=False))
    else:
        run(sys.argv[1])
