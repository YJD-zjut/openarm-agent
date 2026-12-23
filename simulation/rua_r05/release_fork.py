"""R05W isolated deterministic release comparison, no policy or guard changes."""
import json, sys
from pathlib import Path
from hashlib import sha256
from rua_r05.withdrawal_witness import args, Body, DuplexSession, config, pins, check, one

CASES = {'D162': ('S030',301,'hand_or_table'), 'D163': ('S030',301,'supported_open'),
         'D164': ('S029',277,'supported_open')}

def inputs(tag):
    source,step,mode=CASES[tag]
    files={path:h for h,path in (line.split(maxsplit=1) for line in
          Path(f'rua_r05/results/{source}/originals.sha256').read_text().splitlines())}
    path=one(k for k in files if k.endswith('/control/audit.jsonl'))
    root=Path(path).parts[0]
    def read(name):
        k=root+'/'+name
        data=(Path('runs')/k).read_bytes()
        check(sha256(data).hexdigest()==files[k],k)
        return data.splitlines()
    audits=list(map(json.loads,read('control/audit.jsonl')))
    edge=one(a for a in audits if a['start']==step)
    prefix=audits[:audits.index(edge)]
    check(edge['cmd']==dict(grip=-1,release_continuity='hand_or_table'),'reference')
    check(all(not a['errors'] and not a['error'] and a['receipt']['status']=='segment_finished'
              for a in prefix),'unconfirmed prefix')
    check(prefix[-1]['end']==step and prefix[-1]['table_phases']['dispatch_table'] is True,'dispatch')
    commands=[args(a['cmd']) for a in prefix[1:]]
    return root,prefix[1:],commands,read('evaluation/trace.jsonl')[:step],mode

def run(tag):
    root,ops,commands,trace,mode=inputs(tag)
    pins()
    info=dict(tag=tag,source=root,step=len(trace),mode=mode,role='developer physical intervention')
    with Path('runs/g-attempt-R05'+tag).open('x') as f:
        json.dump(info,f)
    b=Body(config('R05W',paced=True))
    print(b.run,flush=True)
    try:
        s=DuplexSession(b,'conditional')
        try:
            s.source='deterministic'
            s.phase_check=True
            s.event('release_fork',**info)
            for i,(a,(name,values)) in enumerate(zip(ops,commands),1):
                result=s.actor('prefix'+str(i),name,values)
                check(result['status']=='motion_completed' and not s.unknown and not s.current()['locked'],'prefix stopped')
                actual=json.loads((b.run/'control/audit.jsonl').read_text().splitlines()[-1])
                check(actual['cmd']==a['cmd'] and actual['end']==a['end'],'command/boundary mismatch')
                check((b.run/'evaluation/trace.jsonl').read_bytes().splitlines()==trace[:a['end']],'trace mismatch')
            s.event('matched_source_prefix',steps=len(trace),source=root)
            r=s.actor('alternative','gripper',dict(command='open',release_control='zero_increment',
                                                    release_continuity=mode))
            print(r['status'],r.get('reason'),s.current()['steps'],flush=True)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':run(sys.argv[1])
