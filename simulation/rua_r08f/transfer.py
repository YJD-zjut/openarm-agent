"""New deterministic R07W instances. Never continue an unknown session."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from rua_r08f.release import (ReplaySession, Body, TRACE, LOAD, config, verify_boxes, check,
                              pins, read, placement, lines, audit_tail, panda)
from rua_r08f.ledger import export, digest

MODES={'F010':('F008',False),'F011':('F009',False),'F012':('F009',True),'F013':('F008',True)}


def source(tag):
    folder=Path('rua_r08f')/tag
    summary=json.loads((folder/'report.json').read_bytes())
    root=Path('runs')/summary['cost']['run']
    hashes={k:v for v,k in (line.split('  ',1) for line in (folder/'originals.sha256').read_text().splitlines())}
    for file in (next(root.glob('?'*32+'.jsonl')),root/'actual.xml',root/'control/audit.jsonl',
                 root/'evaluation/a11.jsonl',root/TRACE,root/LOAD,root/'re_window.json'):
        check(hashes[str(file.relative_to('runs'))]==digest(file),'source digest')
    verify_boxes(root/'actual.xml','R07W')
    ev,ops=read(root)
    q=audit_tail(ev,ops)
    check(ops[-1]['start']=={'F008':128,'F009':104}[tag] and
          q['prefix_count']==len(ops)-2,'source identity')
    check(ops[-2]['end46']['contact_facts']==dict(empty=False,supported=tag=='F009',
                                                   opposed_recent=True),'source support')
    return root,{e['id']:e for e in ev},ops


def alternative(s,tag):
    x=s.current()
    def attempt(k,tool,args):
        out=s.actor(k,tool,args)
        print(k,out['status'],s.current()['steps'],flush=True)
        return out['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    parent,zero=MODES[tag]
    if parent=='F008':
        # Preserve the lateral goal and orientation. Original model proposed
        # 20 mm in the steady trial instead of maintaining 31 mm in this one.
        xyz=list(x['eef']);xyz[2]=.020
        if not attempt('further_descent','lower_until_support',dict(xyz_m=xyz)):return
        x=s.current()
    if not x['contact_checks']['supported']:return
    if not attempt('opening','gripper',dict(command='open',release_continuity='supported_open',
                  **(dict(release_control='zero_increment') if zero else {}))):return
    x=s.current()
    if not (x['contact_checks']['empty'] and x['status']=='confirmed'):return
    xyz=list(x['eef']);xyz[2]+=.10
    attempt('withdraw','move',dict(frame='world',xyz_m=xyz,orientation=dict(quat_xyzw=x['quat'])))


def run(tag):
    parent,zero=MODES[tag]
    root,by,ops=source(parent)
    check(os.environ.get('EVORUA_R08F_LOADS')=='by-slot','load profile')
    class Matched(Body):
        worker_flags=('--r06-'+json.loads((root/'re_window.json').read_bytes())['signal'],)
    pins()
    with Path('runs/g-attempt-R08'+tag).open('x') as f:
        json.dump(dict(source=root.name,parent=parent,tag=tag,model_calls=0,role='developer',zero=zero,
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()), f)
    body=Matched(config('R07W',paced=True))
    try:
        print(body.run,flush=True)
        check((body.run/'actual.xml').read_bytes()==(root/'actual.xml').read_bytes(),'fixture mismatch')
        session=ReplaySession(body,'conditional')
        try:
            session.source='replay'
            trace=(root/TRACE).read_bytes().splitlines()
            for i,o in enumerate(ops[1:-1]):
                key=o['receipt']['execution']
                intent=by[by[key]['decision']]['intent']
                check(o['receipt']['status']=='segment_finished' and not o['error'] and not o['errors'],'unverified')
                check(intent['name'] in ('move','gripper','lower_until_support'),'prefix')
                result=session.actor('prefix-'+str(i),intent['name'],intent['args'])
                check(result['status']=='motion_completed' and not session.unknown and not session.current()['locked'],'stop')
                check(lines(body.run/'control/audit.jsonl')[-1]['cmd']==o['cmd'],'resolved command')
                check((body.run/TRACE).read_bytes().splitlines()==trace[:o['end']],'physics')
            session.event('matched_transfer',source=root.name,steps=ops[-1]['start'],role='developer')
            session.source='deterministic'
            alternative(session,tag)
        finally:session.close()
    finally:body.close()


def score(root,tag):
    e,a=read(root)
    row=next(r for r in lines(root/'evaluation/a11.jsonl') if r['terminal'])
    samples=lines(root/'evaluation/a11.jsonl')
    start=samples.index(row)
    q=audit_tail(e,a) if e[-1]['unknown'] else None
    if not q:panda(e,a)
    prefix=a[:-1] if q else a
    valid=samples[start:next((i for i,r in enumerate(samples) if q and r['key'][0]==q['unknown']),len(samples))]
    with gzip.open(root/LOAD) as file:
        force=list(map(json.loads,file))
    check(len(force)==25*a[-1]['end'],'load count')
    parts=[]
    for x in a[1:]:
        seg=[r for r in samples if r['key'][0]==x['receipt']['execution']]
        delta=force[x['start']*25:x['end']*25]
        parts.append(dict(cmd=x['cmd'],status=x['receipt']['status'],steps=[x['start'],x['end']],
                     no_contacts=sum(not t['contacts'] for t in delta),
                     clearance_mm=[min(r['objects']['19']['clearance'] for r in seg)*1000,
                                   max(r['objects']['19']['clearance'] for r in seg)*1000],
                     terminal_facts=seg[-1]['facts']))
    result=dict(run=root.name,tag=tag,steps=a[-1]['end'],quarantine=q,
        physical_through_confirmed_step=prefix[-1]['end'],confirmed=placement(valid,19),
        worker_segments=parts,scope='Measured prefix only. Worker suffix is not a verified receipt.')
    if tag in MODES:
        p,_,orig=source(MODES[tag][0])
        t=orig[-1]['start']
        prefix_bytes=b''.join((root/TRACE).read_bytes().splitlines(keepends=True)[:t])
        check(prefix_bytes==b''.join((p/TRACE).read_bytes().splitlines(keepends=True)[:t]),'prefix')
        check([r['cmd'] for r in a[:len(orig)-1]]==[r['cmd'] for r in orig[:-1]],'commands')
        with gzip.open(p/LOAD) as f:
            check(list(map(json.loads,f))[:25*t]==force[:25*t],'forces')
        result.update(replayed=t,trace_sha=sha256(prefix_bytes).hexdigest(),original=p.name)
    result['elapsed_s']=(e[-1]['wall_ns']-next(e['wall_ns'] for e in e if 'wall_ns' in e))/1e9
    return result


def report(tag):
    folder=Path('rua_r08f')/tag
    if tag in MODES:
        job=Path('runs/r08-jobs/R08'+tag)
        root=Path('runs')/Path((job/'log').read_text().splitlines()[0]).name
        result=score(root,tag)
        folder.mkdir()
        result['archive']=export(root,[Path('runs/g-attempt-R08'+tag),job/'log'],folder,
                                 {root/LOAD,root/'evaluation/loads-21.jsonl.gz'})
    else:
        root,_,_=source(tag)
        result=score(root,tag)
    with (folder/'physics.json').open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    a=result['confirmed']
    print(tag,root.name,result['steps'],a['net_m'],a['table_no_finger_s'],a['tcp_withdrawal_m'])


if __name__=='__main__':
    if sys.argv[1]=='report':report(sys.argv[2])
    else:run(sys.argv[1])
