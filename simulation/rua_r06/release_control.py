"""New-instance S010 release control diagnostic, never resume unknown state."""
import json,sys,subprocess
from pathlib import Path
from hashlib import sha256
from rua_r05.order_witness import Body,DuplexSession,pins,config,check


def run(tag):
    check(tag in ('R06D003','R06D004','R06D005','R06D006','R06D009','R06D010','R06D011','R06D012','R06D013'),'tag')
    mode='hand_or_table' if tag=='R06D003' else 'supported_open'
    current=tag=='R06D006'
    source,run_id,steps=('R06S014','5403ea0f89474a8d9d4addac4fedf39e',87) if current else (
        'R06S010','af1e4c6a39d44e448d1649384378ecd3',182)
    reverse=tag in ('R06D009','R06D010','R06D011')
    if reverse:
        source,run_id,steps='R06S020','111c6852c7f3443fa27324c417dc10c5',136
    box=tag in ('R06D012','R06D013')
    if box:
        source,run_id,steps='R06S022','c45806a89bd1403b9e0641bcb981488d',129
    root=Path('runs')/run_id
    refs={k:h for h,k in (x.split('  ',1) for x in Path(f'rua_r06/results/{source}/originals.sha256').read_text().splitlines())}
    def read(name):
        raw=(root/name).read_bytes();check(sha256(raw).hexdigest()==refs[root.name+'/'+name],name);return raw
    ledger=next(root.glob('?'*32+'.jsonl'));events=list(map(json.loads,read(ledger.name).splitlines()))
    audits=list(map(json.loads,read('control/audit.jsonl').splitlines()))
    check(audits[-1]['start']==steps and audits[-1]['receipt']['status']=='unknown','source')
    alternative=dict(command='open',drive_steps=14,release_continuity=mode,release_control='zero_increment')
    if current:
        check(audits[-1]['cmd']==dict(grip=-1,release_continuity='hand_or_table',
                                       release_control='zero_increment'),'unexpected source release')
        del alternative['drive_steps']  # preserve native default, only continuity changes
    if reverse:
        check(audits[-1]['cmd']==dict(grip=-1,drive_steps=12,release_continuity='hand_or_table'),'original')
        alternative=dict(command='open',drive_steps=12,release_continuity='hand_or_table')
        if tag=='R06D009':alternative['stabilize_release']=True
        else:alternative['release_control']='zero_increment'
        if tag=='R06D011':alternative['release_continuity']='supported_open'
    if box:
        check(audits[-1]['cmd']==dict(grip=-1,drive_steps=15,release_continuity='hand_or_table'),'box original')
        check(audits[-2]['table_phases']['dispatch_table'] is True,'source dispatch')
        alternative=dict(command='open',drive_steps=15,release_control='zero_increment',
                         release_continuity='hand_or_table' if tag=='R06D012' else 'supported_open')
    prefix=audits[1:-1]
    check(all(a['receipt']['status']=='segment_finished' and not a['errors'] and not a['error'] for a in prefix),'unconfirmed prefix')
    index={e['id']:e for e in events}
    trace=read('evaluation/trace.jsonl').splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,source_audit=sha256(read('control/audit.jsonl')).hexdigest(),
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                       role='developer control intervention',model_requests=0),f)
    class CueBody(Body):
        worker_flags=('--r06-cue',)
    b=(CueBody if current else Body)(config('R05W',paced=True));print(b.run,flush=True)
    try:
        policy=DuplexSession
        if reverse or box:
            from rua_r05.world_delta import WorldDeltaMixin
            policy=type('DeltaSession',(WorldDeltaMixin,DuplexSession),{})
        s=policy(b,'conditional');s.source='deterministic'
        try:
            s.event('release_control_witness',tag=tag,source=root.name)
            for i,a in enumerate(prefix):
                intent=index[index[a['receipt']['execution']]['decision']]['intent']
                check(intent['name'] in ('move','gripper','maintain_pose','lower_until_support'),'action')
                r=s.actor('prefix'+str(i),intent['name'],intent['args'])
                check(r['status']=='motion_completed' and not s.unknown,'prefix stopped')
                actual=json.loads((b.run/'control/audit.jsonl').read_bytes().splitlines()[-1])
                check(actual['cmd']==a['cmd'] and actual['end']==a['end'],'prefix command')
                check((b.run/'evaluation/trace.jsonl').read_bytes().splitlines()==trace[:a['end']],'physical prefix differs')
            s.event('matched_release_prefix',source=root.name,steps=steps)
            r=s.actor('alternative-release','gripper',alternative)
            s.event('release_control_outcome',result=r,current=s.current())
            print(json.dumps(dict(status=r['status'],unknown=s.unknown,steps=s.current()['steps'])),flush=True)
            if tag in ('R06D005','R06D006','R06D011','R06D012','R06D013') and r['status']=='motion_completed' and not s.unknown:
                x=s.current()
                if tag=='R06D011' or box:
                    check(x['locked'] is False and x['status']=='confirmed' and x['contact_checks']['empty'] is True,'withdrawal precondition')
                goal=list(x['eef']);goal[2]+=.10
                result=s.actor('withdraw-once','move',dict(frame='world',xyz_m=goal,
                               orientation=dict(quat_xyzw=x['quat'])))
                s.event('release_withdrawal',result=result,current=s.current())
                print(json.dumps(dict(withdrawal=result['status'],unknown=s.unknown)),flush=True)

        finally:s.close()
    finally:b.close()


if __name__=='__main__':run(sys.argv[1])
