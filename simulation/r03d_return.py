"""Isolated supported-return diagnostic. No target truth or privileged observations."""
import json,sys
from pathlib import Path
from r03c import Body,Workspace,pins

def probe(s,landing=False,dx=0.):
    src=Path('r03c_data/D14-1')
    rows=map(json.loads,next(src.glob('?'*32+'.jsonl')).read_bytes().splitlines())
    actions=[e['intent'] for e in rows if e['kind']=='decision' and e['intent']['name'] in ('move','gripper','maintain_pose')]
    assert [o['name'] for o in actions]==['move','gripper','move','maintain_pose']
    def issue(i,name,args):
        r=s.actor(str(i),name,args)
        print(i,name,r['status'],r.get('reason'),s.current()['steps'],flush=True)
        return r['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    s.source='replay'
    for i,o in enumerate(actions):
        if not issue(i,o['name'],o['args']):return
    t=(s.arm.run/'evaluation/trace.jsonl').read_bytes().splitlines()
    if len(t)!=86 or t!=(src/'evaluation/trace.jsonl').read_bytes().splitlines()[:86]:
        raise RuntimeError('unmatched start')
    s.source='deterministic'
    # No jaw opening until confirmed support. First return to the original approach pose.
    if landing:
        args={k:actions[0]['args'][k] for k in ('xyz_m','yaw_world_rad')}
        if dx:
            args['xyz_m']=list(args['xyz_m'])
            args['xyz_m'][0]+=dx
            high=list(actions[2]['args']['xyz_m'])
            high[0]+=dx
            if not issue('carry','move',dict(frame='world',xyz_m=high,yaw_world_rad=args['yaw_world_rad'])):return
        if not issue('return','lower_until_support',args):return
        if not s.current()['contact_checks']['supported']:return
    elif not issue('return','move',actions[0]['args']):return
    if not s.current()['contact_checks']['supported']:
        if not issue('hold','maintain_pose',dict(reference='last_target',steps=12)):return
    if s.current()['contact_checks']['supported']:
        if not issue('release','gripper',dict(command='open')):return
        if dx and s.current()['contact_checks']['empty']:
            if not issue('withdraw','move',dict(frame='world',xyz_m=high,yaw_world_rad=args['yaw_world_rad'])):return
            issue('observe_tail','maintain_pose',dict(reference='last_target',steps=12))
if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured'))
    try:
        s=Workspace(b,'conditional')
        try:probe(s)
        finally:s.close()
    finally:b.close()
