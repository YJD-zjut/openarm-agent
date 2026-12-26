"""Deterministic new-instance monitor connection. No model or autonomy claim."""
import json,sys,subprocess
from pathlib import Path
from hashlib import sha256
import numpy as np
from scipy.ndimage import label
from rua_r05.withdrawal_witness import args,config,pins,check
from rua_r05.order_witness import Body
from rua_r05.duplex import DuplexSession
from rua_r06.monitoring import MonitoredMotion


class Session(MonitoredMotion,DuplexSession):pass


def choose(image,colour):
    check(image.shape==(384,384,3) and image.dtype==np.uint8,'image')
    x=image.astype(int)
    mask=(x[:,:,2]>x[:,:,:2].max(axis=2)+40) if colour=='blue' else ((x[:,:,0]>100)&(x[:,:,1]>100)&(x[:,:,2]<80))
    groups,n=label(mask)
    check(n>0,'no visible colour')
    k=max(range(1,n+1),key=lambda j:np.count_nonzero(groups==j))
    yy,xx=np.where(groups==k)
    i=np.argmin((xx-xx.mean())**2+(yy-yy.mean())**2)
    return [int(xx[i]),int(yy[i])]


def run(tag,colour):
    check((tag,colour) in [('R06D001','blue'),('R06D002','yellow'),('R06D008','yellow')],'registered condition')
    root=Path('runs/85444851ac7a43b982a05c6154819b62')
    manifests=Path('rua_r06/results/R06S007/originals.sha256')
    refs={k:h for h,k in (l.split('  ',1) for l in manifests.read_text().splitlines())}
    raw=(root/'control/audit.jsonl').read_bytes()
    check(sha256(raw).hexdigest()==refs[root.name+'/control/audit.jsonl'],'source audit')
    ops=list(map(json.loads,raw.splitlines()))[1:9]
    check(ops[-1]['end']==107 and all(not a['error'] and not a['errors'] and a['receipt']['status']=='segment_finished' for a in ops),'prefix')
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(tag=tag,colour=colour,source=root.name,source_hash=sha256(raw).hexdigest(),role='developer witness; not autonomous',model_requests=0,
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                       worktree=subprocess.check_output(['git','status','--porcelain'],text=True),
                       driver_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),f)
    pins();b=Body(config('R05W',paced=True));print(b.run,flush=True)
    try:
        s=Session(b,'conditional');s.source='deterministic'
        try:
            s.event('monitor_witness',tag=tag,colour=colour,source=root.name)
            for i,a in enumerate(ops):
                name,values=args(a['cmd']);result=s.actor('prefix'+str(i),name,values)
                check(result['status']=='motion_completed' and not s.unknown,'prefix stopped')
                actual=json.loads((b.run/'control/audit.jsonl').read_bytes().splitlines()[-1])
                check(actual['cmd']==a['cmd'] and actual['end']==a['end'],'prefix command boundary')
            check(s.current()['steps']==107,'lift boundary')
            r=s.actor('observe-monitor','observe',{});check(r['status']=='read','observation')
            pixel=choose(b.data['agentview'],colour)
            r=s.actor('select-monitor','monitor_next_move',dict(snapshot_id=s.snapshot['snapshot_id'],pixel=pixel))
            check(r['status']=='read','selection')
            x=s.current();goal=np.array(x['eef'])+np.array([0,.08,0])
            r=s.actor('watched-transfer','move',dict(frame='world',xyz_m=goal.tolist(),orientation=dict(quat_xyzw=x['quat'])))
            s.event('monitor_witness_outcome',result=r,current=s.current())
            print(json.dumps(dict(status=r['status'],reason=r.get('reason'),pixel=pixel,steps=s.current()['steps'],unknown=s.unknown)),flush=True)
            # Do not retry unknown, continue under an unverified brake, or open.
            if not s.unknown and r['status'] in ('motion_completed','partial'):
                read=s.actor('read-after','read_body_state',{})
                s.event('monitor_witness_read',result=read)
                if tag=='R06D008':
                    from rua_r06.handoff import pause
                    pause(s,r)
                if tag in ('R06D002','R06D008') and (r['status']=='motion_completed' or
                        r.get('reason')=='visual_revocation'):
                    current=s.current()
                    next_goal=(np.array(current['eef'])+np.array([0,.01,0])).tolist()
                    result=s.actor('ordinary-after-monitor','move',dict(frame='world',xyz_m=next_goal,
                                    orientation=dict(quat_xyzw=current['quat'])))
                    s.event('monitor_witness_successor',result=result,current=s.current())
                    print(json.dumps(dict(successor=result['status'],unknown=s.unknown)),flush=True)

        finally:s.close()
    finally:b.close()


if __name__=='__main__':run(*sys.argv[1:])
