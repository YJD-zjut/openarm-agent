"""Developer controls only. No task parameters enter the Agent's tools."""
import json,sys,uuid
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r03g_motion import Extended
from r03re_probe import Continuous,config,pins
from r03e_prefix import issue
from r03f_evidence import events,root

def source():
    log=events('FS55')
    rows=list(map(json.loads,(root/'FS55/control/audit.jsonl').read_bytes().splitlines()))
    cmds=[e['cmd'] for e in log if e['kind']=='dispatch']
    if log[-1]['unknown'] or log[-1]['locked'] or len(cmds)!=9 or cmds!=[a['cmd'] for a in rows[1:]] or any(a['error'] or a['errors'] or a['receipt']['status']!='segment_finished' for a in rows):
        raise ValueError('not a confirmed reference')
    return cmds

def move(x):
    return dict(frame='world',xyz_m=list(x),yaw_world_rad=0.)

def prefix(s,count,tilt=0.):
    for i,c in enumerate(source()[:count]):
        if 'grip' in c:
            issue(s,str(i),'gripper',command='close' if c['grip']==1 else 'open')
            continue
        a=move(c['xyz'])
        if 'motion_criteria' in c:a['motion_criteria']=c['motion_criteria']
        if tilt:
            a.pop('yaw_world_rad')
            R=Rotation.from_rotvec([0,tilt,0])*Rotation.from_quat(c['quat'])
            a['orientation']=dict(quat_xyzw=R.as_quat().tolist())
            if not s.snapshot:
                if s.actor('capture'+str(i),'observe',{})['status']!='read':raise RuntimeError('capture')
            p=s.actor('preview'+str(i),'preview_move',a)
            if p['status']!='read' or not p['prediction']['end'] or p['prediction']['peak']['self_contact']:
                raise RuntimeError('incomplete preview or self collision')
        issue(s,str(i),'move',**a)
    if not tilt:
        path='evaluation/trace.jsonl'
        if not (root/'FS55'/path).read_bytes().startswith((s.arm.run/path).read_bytes()):raise RuntimeError('changed prefix')

def advance(s,a):
    from r01_d046 import residual
    state=s.current()
    target=s.prepare_motion('move',a,state)[1]
    initial=residual(target,state)
    last=(np.linalg.norm(initial['target_minus_actual_world_m']),initial['rotation_error_rad'])
    while True:
        r=s.actor(uuid.uuid4().hex,'move',a)
        if r['status']=='motion_completed':return r
        if r['status']!='partial' or r['permission']!='new_check' or s.unknown or s.current()['locked']:
            return r
        gap=(np.linalg.norm(r['target_minus_actual_world_m']),r['rotation_error_rad'])
        if not (gap[0]<last[0] and gap[1]<=last[1]):return r
        # Same world goal, no reapplication of relative increments.
        if r['resolved']['xyz']!=target['xyz'] or r['resolved']['quat']!=target['quat']:return r
        last=gap
        a=dict(frame='world',xyz_m=r['resolved']['xyz'],orientation=dict(quat_xyzw=r['resolved']['quat']))
        if 'motion_criteria' in r['resolved']:a['motion_criteria']=r['resolved']['motion_criteria']

def run(s,tag):
    s.source='deterministic'
    s.event('g_control',tag=tag)
    if tag in ('GS03','GS04'):
        prefix(s,5,.08 if tag=='GS03' else -.08)
        issue(s,'hold','maintain_pose',reference='last_target',steps=12)
    elif tag=='GS05':
        if advance(s,move([.24,.04,.12]))['status']!='motion_completed':return
        for i,n in enumerate([54,54,12]):issue(s,'hold'+str(i),'maintain_pose',reference='last_target',steps=n)
        issue(s,'next','move',**move([.24,.04,.14]))
    elif tag=='GS06':
        prefix(s,5)
        denied=s.actor('reject','gripper',dict(command='open'))
        if denied.get('reason')!='release_support_unconfirmed':raise RuntimeError('unexpected release state')
        code="""o=call('observe')
p=call('surface_point',camera='agentview',snapshot_id=o['snapshot_id'],x=192,y=192)
b=call('read_body_state')
d=call('lower_until_support',xyz_m=[-.0015,.0005,.058],yaw_world_rad=0,motion_criteria={'position_m':.003,'rotation_rad':.045})
if not d['body']['contact_checks']['supported']:
    d=call('lower_until_support',xyz_m=[-.0035,.0006,.02],yaw_world_rad=0)
if d['body']['contact_checks']['supported']:
    r=call('gripper', command='open')
    if r['body']['contact_checks']['empty']:
        call('move',frame='world',xyz_m=[.08,0,.14],yaw_world_rad=0)
result=[p['status'],b['body']['steps'],d['physical_feedback']['stop']]"""
        r=s.actor('program','workspace',dict(key='test',code=code))
        print(r['status'],r['output'].get('error'),r['output'].get('result'))
    else:raise ValueError(tag)

def control(tag,fn=run,cls=Extended,*,scene='E02'):
    pins()
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:f.write(tag)
    b=Continuous(config(scene,paced=True))
    try:
        s=cls(b,'conditional')
        try:fn(s,tag)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':control(sys.argv[1])
