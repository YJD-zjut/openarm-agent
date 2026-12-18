"""Replay confirmed Panda commands only. No evaluator state in the action arguments."""
import json,sys,time
from pathlib import Path
from r03e_boxes import config
from r03d_place import Body,Place,pins

SCENES={'ES09':'E05','ES10':'E02'}
def load(tag):
    src=Path('r03c_data')/tag
    if json.loads((src/'config.json').read_bytes())!=config(SCENES[tag]):raise ValueError('scene')
    log=list(map(json.loads,next(src.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    audit=list(map(json.loads,(src/'control/audit.jsonl').read_bytes().splitlines()))
    cmds=[e['cmd'] for e in log if 'cmd' in e]
    if (log[-1]['kind']!='end' or log[-1]['unknown'] or log[-1]['locked'] or len(cmds)+1!=len(audit)
        or any(a['errors'] or a['error'] or a['receipt']['status']!='segment_finished' for a in audit)):
        raise ValueError('unconfirmed source')
    return cmds,(src/'evaluation/trace.jsonl').read_bytes()

def issue(s,cid,name,**args):
    r=s.actor(cid,name,args)
    print(cid,r['status'],r.get('reason'),s.current()['steps'],flush=True)
    if s.unknown or s.current()['locked'] or r['status']!='motion_completed':raise RuntimeError('stopped')

def replay(s,tag):
    cmds,trace=load(tag)
    s.source='replay'
    for i,c in enumerate(cmds):
        if c=={'grip':1}:issue(s,str(i),'gripper',command='close')
        elif set(c)=={'xyz','quat','motion_criteria'} and c['quat']==[1.,0.,0.,6.123233995736766e-17]:
            issue(s,str(i),'move',frame='world',xyz_m=c['xyz'],yaw_world_rad=0.,motion_criteria=c['motion_criteria'])
        else:raise ValueError('command')
    if (s.arm.run/'evaluation/trace.jsonl').read_bytes()!=trace:raise RuntimeError('unmatched prefix')
    s.event('matched_prefix',parent=tag,steps=s.current()['steps'])
    return cmds[-3]['xyz'][2],cmds[-1]['xyz']

def fixed(s,tag,*,reference='last_target',offset=0.):
    z,high=replay(s,tag)
    s.source='deterministic'
    issue(s,'down','lower_until_support',xyz_m=[*high[:2],z-offset],yaw_world_rad=0.)
    if not s.current()['contact_checks']['supported']:
        issue(s,'settle','maintain_pose',reference=reference,steps=12)
    if not s.current()['contact_checks']['supported']:return
    issue(s,'release','gripper',command='open')
    if not s.current()['contact_checks']['empty']:return
    issue(s,'retreat','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    issue(s,'tail','maintain_pose',reference='last_target',steps=12)

def run(tag,fn=fixed,*,paced=False,session=Place):
    pins()
    load(tag)
    b=Body(config(SCENES[tag],paced=paced))
    try:
        s=session(b,'conditional')
        try:fn(s,tag)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':
    if sys.argv[2:] not in ([],['--paced']):raise ValueError('mode')
    run(sys.argv[1],paced=bool(sys.argv[2:]))
