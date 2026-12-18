"""Read-only independent audit of the first real FS proposal application."""
import json,sys,math
from pathlib import Path


def review(root):
    samples=[]
    for tag in ('FS03','FS04','FS05'):
        p=root/tag
        def load(f):
            return list(map(json.loads,f.read_bytes().splitlines()))
        ev=load(next(p.glob('?'*32+'.jsonl')))
        trace=load(p/'clock.jsonl')
        ticks=[r for r in trace if r['kind']=='input']
        states=[r for r in trace if r['kind']=='sample']
        steps=[x['step'] for x in ticks]
        assert steps==[r['step'] for r in states]==list(range(11,steps[-1]+1))
        proposal,=[x for x in ev if x['kind']=='proposal_read']
        pub,=[x for x in trace if x['kind']=='publish' and x['step']==16]
        bound,=[x for x in ev if x['kind']=='handoff_boundary']
        assert proposal['captured']<=pub['ns']<=proposal['received']<=proposal['ready_ns']
        allowed=[x for x in ev if x['kind']=='opportunity' and x['admit']]
        disp=[x for x in ev if x['kind']=='dispatch' and x['wall_ns']>bound['wall_ns']]
        assert sum(x['cmd'].get('hold_steps',0) for x in disp)==24
        write=[x for x in disp if 'hold_steps' not in x['cmd']]
        assert len(write)==len(allowed)==int(tag!='FS05')
        if write:
            x=write[0]
            assert x['cmd']['xyz']==proposal['args']['xyz_m']
            inp=ticks[allowed[0]['step']+1-11]
            assert inp['ns']>=x['wall_ns']>=allowed[0]['wall_ns']>=proposal['ready_ns']
        assert not ev[-1]['unknown']
        samples.append((load(p/'evaluation/trace.jsonl'),ticks))
        print(tag,len(samples[-1][0]),bound['mode'],inp['step'] if write else None,
              round(math.dist(states[74-11]['eef'],proposal['args']['xyz_m'])*1000,4),
              round(math.dist(states[-1]['eef'],proposal['args']['xyz_m'])*1000,4))
    for i,j,k in [(0,1,50),(1,2,74)]:
        assert samples[i][0][:k]==samples[j][0][:k]
        for u,v in zip(samples[i][1][:k-10],samples[j][1][:k-10]):
            assert u['u']==v['u']


if __name__=='__main__':
    review(Path(sys.argv[1]))
