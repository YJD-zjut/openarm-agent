"""New-instance S010 release control diagnostic, never resume unknown state."""
import json,sys,subprocess
from pathlib import Path
from hashlib import sha256
from rua_r05.order_witness import Body,DuplexSession,pins,config,check


def run(tag):
    check(tag in ('R06D003','R06D004','R06D005'),'tag')
    mode='hand_or_table' if tag=='R06D003' else 'supported_open'
    root=Path('runs/af1e4c6a39d44e448d1649384378ecd3')
    refs={k:h for h,k in (x.split('  ',1) for x in Path('rua_r06/results/R06S010/originals.sha256').read_text().splitlines())}
    def read(name):
        raw=(root/name).read_bytes();check(sha256(raw).hexdigest()==refs[root.name+'/'+name],name);return raw
    ledger=next(root.glob('?'*32+'.jsonl'));events=list(map(json.loads,read(ledger.name).splitlines()))
    audits=list(map(json.loads,read('control/audit.jsonl').splitlines()))
    check(audits[-1]['start']==182 and audits[-1]['receipt']['status']=='unknown','source')
    prefix=audits[1:-1]
    check(all(a['receipt']['status']=='segment_finished' and not a['errors'] and not a['error'] for a in prefix),'unconfirmed prefix')
    index={e['id']:e for e in events}
    trace=read('evaluation/trace.jsonl').splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,source_audit=sha256(read('control/audit.jsonl')).hexdigest(),
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                       role='developer control intervention',model_requests=0),f)
    b=Body(config('R05W',paced=True));print(b.run,flush=True)
    try:
        s=DuplexSession(b,'conditional');s.source='deterministic'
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
            s.event('matched_release_prefix',source=root.name,steps=182)
            r=s.actor('alternative-release','gripper',dict(command='open',drive_steps=14,
                release_continuity=mode,release_control='zero_increment'))
            s.event('release_control_outcome',result=r,current=s.current())
            print(json.dumps(dict(status=r['status'],unknown=s.unknown,steps=s.current()['steps'])),flush=True)
            if tag=='R06D005' and r['status']=='motion_completed' and not s.unknown:
                x=s.current()
                goal=list(x['eef']);goal[2]+=.10
                result=s.actor('withdraw-once','move',dict(frame='world',xyz_m=goal,
                               orientation=dict(quat_xyzw=x['quat'])))
                s.event('release_withdrawal',result=result,current=s.current())
                print(json.dumps(dict(withdrawal=result['status'],unknown=s.unknown)),flush=True)

        finally:s.close()
    finally:b.close()


if __name__=='__main__':run(sys.argv[1])
