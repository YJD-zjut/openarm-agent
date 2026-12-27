"""Fresh fixture. Reconstruct C's verified prefix, never restart its isolated writer."""
import json,sys,subprocess
from hashlib import sha256
from pathlib import Path
from rua_r05.order_witness import Body,DuplexSession,pins,config,check
from rua_r05.world_delta import WorldDeltaMixin
from rua_r05.withdrawal_witness import args


class Cue(Body):
    worker_flags=('--r06-aircue',)


class Policy(WorldDeltaMixin,DuplexSession):
    pass


def run(tag):
    new_height={'R07D101':None,'R07D102':.032}[tag]
    src='cdb974ebf2ba48babdf5726596147b16'
    manifest={n:h for h,n in (s.split() for s in Path('rua_r07/results/R07S003/originals.sha256').read_text().splitlines())}
    def read(k):
        name=src+'/'+k
        data=(Path('runs')/name).read_bytes()
        check(sha256(data).hexdigest()==manifest[name],k)
        return data.splitlines()
    trace=read('evaluation/trace.jsonl')
    ops=list(map(json.loads,read('control/audit.jsonl')))
    check([o['end'] for o in ops]==[10,34,48,60,63],'source boundaries')
    check(ops[-1]['cmd']['xyz']==[0.,0.,.04] and ops[2]['cmd']['xyz']==[-.08,.14,.075],'source targets')
    check(all(o['receipt']['status']=='segment_finished' for o in ops[:-1]),'prefix status')
    pins()
    record=dict(code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),tag=tag,source=src,
        altered_z=new_height,role='developer simulated intervention; not an actor decision')
    with Path('runs/g-attempt-'+tag).open('x') as f:json.dump(record,f)
    b=Cue(config('R05W',paced=True))
    print(b.run,flush=True)
    try:
        s=Policy(b,'conditional')
        s.source='deterministic'
        try:
            s.event('r07b_control',**record)
            for i,o in enumerate(ops[1:],1):
                name,a=args(o['cmd'])
                if i==2 and new_height is not None:a['xyz_m']=[*a['xyz_m'][:2],new_height]
                if i==4:a['frame']='world_delta'
                v=s.actor('diagnostic'+str(i),name,a)
                s.event('r07b_effect',number=i,command=a,result=v)
                print(i,v['status'],s.current()['steps'],s.current()['eef'],s.unknown,flush=True)
                if s.unknown or s.current()['locked'] or v['status']!='motion_completed':break
                if i<=(3 if new_height is None else 1):
                    actual=json.loads((b.run/'control/audit.jsonl').read_bytes().splitlines()[-1])
                    check(actual['cmd']==o['cmd'] and actual['end']==o['end'],'prefix command')
                    check((b.run/'evaluation/trace.jsonl').read_bytes().splitlines()==trace[:o['end']],'state prefix')
                    s.event('r07b_prefix_match',steps=o['end'])
        finally:s.close()
    finally:b.close()

if __name__=='__main__':run(sys.argv[1])
