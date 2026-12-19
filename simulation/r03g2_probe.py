"""Developer controls. Only completed, reconciled prefix states are continued."""
import sys,json
from r03g2 import Session
from r03g_probe import control,issue,prefix,move
from r03g_routes import run as route
from r03g_probe import run as program

def run(s,tag):
    s.source='deterministic'
    s.event('g2_control',tag=tag)
    if tag=='G2S43':
        print('upper',s.current().get('workspace_upper_z'))
        r=s.actor('high','move',move([-.15,-.02,.5]))
        print('high',r['status'],r.get('reason'),s.current()['eef'])
    elif tag in ('G2S39','G2S40','G2S41'):
        prefix(s,5)
        p=s.current()['eef'].copy();p[0]-=.03
        a=dict(move(p),motion_criteria=dict(position_m=1e-7,rotation_rad=.045),continuation='contact_checked')
        r=s.actor('precise','move',a)
        print('loaded54',r['status'],r.get('permission'),r.get('reason'),s.current()['steps'])
        if r['status']=='partial' and r.get('permission')=='new_check':
            if tag=='G2S41':p[2]+=.01
            issue(s,'next','move',**dict(move(p),continuation='contact_checked'))
    elif tag in ('G2S29','G2S30','G2S31','G2S32','G2S34','G2S35','G2S36','G2S37','G2S38'):
        from r03g_compare import root,trace
        from r03g_delegate import absolute
        source='G2S28' if tag in ('G2S37','G2S38') else 'G2S27'
        src=root/source
        audit=list(map(json.loads,(src/'control/audit.jsonl').read_text().splitlines()))
        end=audit[-1]['start']
        cmds=audit[1:-1]
        assert all(not row['error'] and not row['errors'] for row in cmds)
        for i,row in enumerate(cmds):
            cmd=row['cmd']
            if 'grip' in cmd:
                a=dict(command='close' if cmd['grip']==1 else 'open')
                if 'drive_steps' in cmd:a['drive_steps']=cmd['drive_steps']
                issue(s,str(i),'gripper',**a)
            else:
                a=absolute(cmd)
                if 'until_support' in cmd:
                    a.pop('frame')
                    issue(s,str(i),'lower_until_support',**a)
                else:issue(s,str(i),'move',**a)
        assert trace(source)[:end]==(s.arm.run/'evaluation/trace.jsonl').read_bytes().splitlines()
        if tag=='G2S32':
            r=s.actor('wait','maintain_pose',dict(reference='current_state',steps=12))
            print('settle',r['status'],r.get('reason'),s.current()['steps'])
            if r['status']!='motion_completed' or s.unknown:return
        opt=dict(release_control='zero_increment') if tag=='G2S34' else dict(stabilize_release=True) if tag!='G2S32' else {}
        if tag=='G2S35':opt=dict(release_continuity='hand_or_table')
        if tag in ('G2S36','G2S37','G2S38'):opt=dict(release_control='zero_increment',release_continuity='supported_open')
        r=s.actor('open','gripper',dict(command='open',drive_steps=12,**opt))
        print('damped',r['status'],r.get('reason'),s.current()['steps'])
        if tag in ('G2S36','G2S37','G2S38') and r['status']=='motion_completed' and not s.unknown:
            x=s.current()
            p=list(x['eef']);p[2]+=.1
            issue(s,'withdraw','move',frame='world',xyz_m=p,orientation=dict(quat_xyzw=x['quat']))
            assert s.actor('release_view','observe',{})['status']=='read'

    elif tag=='G2S24':
        issue(s,'first','move',**move([-.12,-.27,.24]))
        r=s.actor('long','move',move([-.12,.27,.24]))
        print('long',r['status'],r.get('reason'),s.current()['eef'],len(r.get('components',[])))
    elif tag in ('G2S25','G2S26'):
        a=dict(frame='world',xyz_m=[.04,.05,.17],orientation=dict(rotation_frame='world',rotation_vector_rad=[0.,0.,.12]))
        p=s.actor('p','preview_move',a)
        assert p['status']=='read'
        arg=dict(route='auto') if tag=='G2S25' else dict(segments=3)
        r=s.actor('follow','follow_plan',dict(ref=p['ref'],**arg))
        print('path',r['status'],r['output'].get('error'),s.current()['eef'])
    elif tag=='G2S18':
        for i,n in enumerate((1,3,7)):
            issue(s,str(i),'gripper',command='close',drive_steps=n)
            print('gap',n,s.current()['gap_m'])
            if not i:
                issue(s,'pulse_move','move',**move([-.15,-.01,.26]))
                print('postmove',s.current()['gap_m'])
        issue(s,'open','gripper',command='open')
        print('gap restored',s.current()['gap_m'])
    elif tag in ('G2S19','G2S42','G2S44'):
        program(s,'GS06')
    elif tag=='G2S03':
        issue(s,'long','maintain_pose',reference='current_state',steps=120)
        x=s.current()
        issue(s,'rotate','move',frame='world',xyz_m=x['eef'],
              orientation=dict(rotation_vector_rad=[0,0,.18],rotation_frame='world'))
        p=s.actor('program','workspace',dict(key='read',code="""a=call('observe')
b=call('observe')
r=call('move',frame='current_tcp',xyz_m=[0,0,.01],orientation={'rotation_frame':'tcp','rotation_vector_rad':[0,0,0]})
result=[a['snapshot_id'],b['snapshot_id'],r['status']]"""))
        refs=p['output'].get('result',[])
        print(p['status'],refs,len(s.program_frames),flush=True)
        ids=[json.loads(m['content'][0]['text'])['snapshot']['snapshot_id'] for m in s.program_frames]
        assert len(set(ids))==2 and ids==refs[:2]
    elif tag in ('G2S04','G2S05'):
        prefix(s,5,.08 if tag=='G2S04' else 0.)
        x=s.current()
        a=dict(xyz_m=[*x['eef'][:2],.02])
        if tag=='G2S05':a['yaw_world_rad']=0.
        r=s.actor('down','lower_until_support',a)
        print('lower',r['status'],r.get('reason'),r.get('physical_feedback'),flush=True)
    elif tag=='G2S06':
        program(s,'GS06')
    elif tag in ('G2S22','G2S23'):
        prefix(s,5)
        p=s.current()['eef'].copy()
        if tag=='G2S22':p[0]-=.03
        else:p[2]=.022
        assert s.actor('view','observe',{})['status']=='read'
        ref=s.actor('preview','preview_move',move(p))['ref']
        # Enclose the observed grazing surface, including its side beyond
        # the old nominal box. Symmetric pad extent is a proxy, not truth.
        r=s.actor('carry','follow_plan',dict(ref=ref,route='carry',
            min_tcp_m=[-.052,-.034,-.029],max_tcp_m=[.029,.034,.029]))
        print(r['status'],r['output'].get('error'),s.current()['steps'])
        if tag=='G2S23':assert s.current()['steps']==100
    elif tag in ('G2S20','G2S21'):
        route(s,'GS18' if tag=='G2S20' else 'GS19')
    elif tag in ('G2S07','G2S08'):
        route(s,'GS18' if tag=='G2S07' else 'GS19')
    elif tag=="G2S17":
        prefix(s,5)
        assert s.actor("view","observe",{})["status"]=="read"
        for c in ("agentview","robot0_eye_in_hand"):
            r=s.actor(c,"detail",dict(camera=c,x=192,y=192,snapshot_id=s.snapshot["snapshot_id"]))
            print(c,r["status"],r.get("packet"))
            assert r["status"]=="read"
    elif tag=="G2S10":
        prefix(s,5)
        p=s.current()["eef"].copy()
        p[0]-=.03
        issue(s,"direct","move",**move(p))
    elif tag=='G2S09':
        x=s.current()
        a=dict(frame='world',xyz_m=[.14,.04,.12],orientation=dict(approach_world=[0,0,-1],free_roll=True))
        p=s.actor('preview','preview_move',a)
        print('preview',p['status'],p.get('reason'))
        if p['status']=='read':
            r=s.actor('track','follow_plan',dict(ref=p['ref'],route='track'))
            print('tracking',r['status'],r['output'].get('error'))
    else:raise ValueError(tag)
if __name__=='__main__':control(sys.argv[1],run,Session,scene='E05' if sys.argv[1] in ('G2S37','G2S38') else 'E02')
