"""C16 deterministic physical counterfactual. Reuse C15 commands, never its state."""
from r03c import run,sys,Path,json
import hashlib

def probe(s):
    mode=sys.argv[1]
    if mode not in ('open','current_state','last_target'): raise ValueError(mode)
    raw=Path('r03c_data/C15.json').read_bytes()
    s.source='replay'
    s.event('tail_probe',mode=mode,source_sha=hashlib.sha256(raw).hexdigest())
    for i,row in enumerate(json.loads(raw)['commands'][1:3]):
        cmd=row['cmd']
        r=s.actor('prefix'+str(i),'move',dict(frame='world',xyz_m=cmd['xyz'],yaw_world_rad=0,
                                               motion_criteria=cmd['motion_criteria']))
        print(i,r['status'],s.current()['steps'],flush=True)
        if r['status']!='motion_completed' or s.current()['locked'] or s.unknown:return
        if s.current()['steps']!=row['end']:raise RuntimeError('prefix step mismatch')
    if mode=='open':r=s.actor('tail','gripper',dict(command='open'))
    else:r=s.actor('tail','maintain_pose',dict(reference=mode,steps=2))
    print(mode,r['status'],s.current()['steps'])
if __name__=='__main__':run(3502,probe)
