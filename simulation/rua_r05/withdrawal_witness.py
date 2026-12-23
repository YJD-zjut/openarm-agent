"""S028 physical route diagnostic. No model, privileged state or new permission."""
import json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.order_witness import Body,DuplexSession,pins,config,check,one

def args(cmd):
    c=dict(cmd)
    if 'grip' in c:
        grip=c.pop('grip')
        return 'gripper',dict(command='close' if grip==1 else 'open',**c)
    if c.pop('until_support',False):
        c.pop('quat')
        check(set(c)=={'xyz'},'support command')
        return 'lower_until_support',dict(xyz_m=c['xyz'])
    check(set(c)=={'xyz','quat'},'translation command')
    return 'move',dict(frame='world',xyz_m=c['xyz'],orientation=dict(quat_xyzw=c['quat']))

def run(root,tag):
    check(tag in ('R05D151','R05D152'),'tag')
    root=Path(root)
    ledger=one(root.glob('?'*32+'.jsonl'))
    baseline=json.loads(Path('rua_r05/results/S028/audit.json').read_bytes())
    check(sha256(ledger.read_bytes()).hexdigest()==baseline['input_sha256'][ledger.name],'source')
    audits=list(map(json.loads,(root/'control/audit.jsonl').read_bytes().splitlines()))
    check(audits[-1]['start']==300 and audits[-1]['receipt']['status']=='unknown','boundary')
    check(all(not a['errors'] and not a['error'] and a['receipt']['status']=='segment_finished' for a in audits[:-1]),'prefix unconfirmed')
    middle=json.loads((root/'63.response').read_bytes())['choices'][0]['message']['tool_calls'][0]['function']
    check(middle['name']=='preview_move','alternate source')
    waypoint=json.loads(middle['arguments'])
    check(set(waypoint)=={'frame','xyz_m','yaw_world_rad'},'alternate fields')
    old_trace=(root/'evaluation/trace.jsonl').read_bytes().splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,role='developer physical intervention',route=tag,
                       source_ledger_sha256=sha256(ledger.read_bytes()).hexdigest()),f)
    b=Body(config('R05W',paced=True))
    try:
        s=DuplexSession(b,'conditional');s.source='deterministic'
        try:
            s.event('withdrawal_witness',tag=tag,source=root.name)
            for i,a in enumerate(audits[1:-1],1):
                name,values=args(a['cmd'])
                result=s.actor('prefix'+str(i),name,values)
                check(result['status']=='motion_completed' and not s.unknown and not s.current()['locked'],'prefix stopped')
                actual=json.loads((b.run/'control/audit.jsonl').read_text().splitlines()[-1])
                check(actual['cmd']==a['cmd'] and actual['end']==a['end'],'command/boundary mismatch')
                check((b.run/'evaluation/trace.jsonl').read_bytes().splitlines()==old_trace[:a['end']],'trace mismatch')
                print('matched',i,a['end'],flush=True)
            s.event('matched_source_prefix',source=root.name,steps=300,
                    trace_sha256=sha256(b'\n'.join(old_trace[:300])+b'\n').hexdigest())
            candidates=([('earlier_agent_proposal','move',waypoint)] if tag=='R05D152' else [])
            name,values=args(audits[-1]['cmd']);candidates.append(('same_final_target',name,values))
            for cid,name,values in candidates:
                r=s.actor(cid,name,values)
                print(cid,r['status'],r.get('reason'),s.current()['steps'],flush=True)
                if s.unknown or s.current()['locked'] or r['status']!='motion_completed':break
            if tag=='R05D151':
                actual=(b.run/'evaluation/trace.jsonl').read_bytes().splitlines()
                check(actual==old_trace,'direct reproduction mismatch')
                s.event('matched_source_full_trace',steps=304)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(*sys.argv[1:])
