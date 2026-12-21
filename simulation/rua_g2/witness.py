"""G2M EXP01 developer-selected integration witnesses, not agent decisions."""
import sys
import numpy as np
from jsonschema import validate
from backend import put
from plan import Rot,fk
from rua_g2.episode import General
from rua_g2.body import OFFSET,candidates


def witness(case, *, tilt_rad=0., neighbor=False):
    if (tilt_rad or neighbor) and case != "footprint":
        raise ValueError("only footprint has a support basis")
    e = General('E05','place')
    cfg,tools,_,_ = e.setup()
    if case in ('curved','tight'):
        cfg['shapes09'][0]=['fruit',[.058,.050,.052]]
        cfg['case']='G2M-curved'
    if case in ('no_top','refined','footprint'):
        cfg['no_patches']=True
    if case=='pose':
        cfg['objects'][0][0] += .015
    if neighbor:
        # Development control: similar material beside, outside the selected ROI.
        cfg["objects"][1]=[.042,-.025,.12,"yellow"]
    schema = {t['function']['name']:t['function']['parameters'] for t in tools}
    s = e.sim_class(cfg)
    print(case,s.run.name,tilt_rad,neighbor,flush=True)
    ev = dict(observations=[],calls=[],search=[])
    def call(n,**a):
        validate(a,schema[n])
        row = dict(tool=n,args=a)
        ev['calls'].append(row)
        try:
            r = row['result'] = e.call(s,n,a,ev)
            print(n,r.get('status',''),r.get('error',''),r.get('reason',''),flush=True)
            return r
        except Exception as exc:
            row['exception'] = str(exc)
            raise
    def snap():
        return call('get_robot_snapshot')['snapshot_id']
    def grip(cmd,ref=None):
        extra = dict(contact_ref=ref) if ref else {}
        return call('execute_robot_action',action='gripper',gripper_command=cmd,
                    assessment=dict(holding_state='empty',reason='developer empty-hand fixture',
                                    ready_to_close=True,concrete_blockers=[]),
                    after_operation=len(s.ops),snapshot_id=s.snap,**extra)
    def reject(fn,why):
        try:
            fn()
        except ValueError as err:
            assert str(err)==why,err
        else:
            raise AssertionError(why)
    try:
        sid = snap()
        cam = dict(snapshot_id=sid,camera='d415')
        top = None if case in ('curved','tight','no_top','refined','footprint') else s.views['d415'][1]
        if case=='direct':
            ref = call('select_contact',**cam,index=1)['contact_ref']
            assert not s.plans and not s.focus and s.verified(ref)[0]=='block0'
            assert grip('close')['dispatched'] is False
            bad = call('select_contact',**cam,pixel=list(map(int,top['uv'])),
                       center_base_m=s.association_center(s.views['d415'][0]).tolist())
            assert grip('close',bad['contact_ref'])['dispatched'] is False
            assert len(s.ops)==0 and not s.planner.allowed
            # Independent closure using a selected pixel, not the preview.
            px = call('select_contact',**cam,pixel=list(map(int,top['uv'])),
                      center_base_m=s.association_center(top).tolist())
            r = grip('close',px['contact_ref'])
            assert r['status']=='completed' and not s.planner.allowed and not s.planner.payload
            snap()
            assert grip('close',ref)['dispatched'] is False
            assert grip('open')['status']=='completed'
        elif case=='identity':
            center = s.association_center(top)
            # Visible side sample below top. No top patch passed to selector.
            obs = s.cameras_by_id[sid,'d415']
            ys,xs = np.where(obs.view.valid & (np.linalg.norm(obs.view.xyz-center,axis=2)<.031)
                             & (obs.view.xyz[:,:,2]<center[2]+.005))
            x,y = int(xs[len(xs)//2]),int(ys[len(ys)//2])
            region = [x-3,y-3,x+8,y+6]
            sample = call('select_contact',**cam,pixel=[x,y],box=region,center_base_m=center.tolist())
            print('side',sample)
            key = sample['contact_ref']
            assert s.verified(key)[0]=='block0' and sample['full_width_m'] is None
            assert sample['pixel']!=sample['box_center_px']
            missed = call('select_contact',**cam,pixel=[320,330],center_base_m=center.tolist())
            assert grip('close',missed['contact_ref'])['dispatched'] is False
            reject(lambda:s.measure(**cam,pixel=[x,y],box=[1,2,3,4]),'invalid_or_occluded_pixel')
            assert s.verified(key)[0]=='block0'
            old = s.visible_ids['d415'][y,x].copy()
            s.visible_ids['d415'][y,x,0] = s.m.geom('block1').id
            assert grip('close',key)['dispatched'] is False
            s.visible_ids['d415'][y,x] = old
            obs.view.valid[y,x]=False
            assert grip('close',key)['dispatched'] is False
            obs.view.valid[y,x]=True
            obs.K[0,0]+=1
            assert grip('close',key)['dispatched'] is False
            obs.K[0,0]-=1
            assert len(s.ops)==0
            assert candidates({'a':0,'b':3},np.array([.016,0,0,-.016,0,0]),np.zeros(3))==['a','b']
            assert candidates({'a':0},np.array([.017,0,0]),np.zeros(3))==[]
            snap()
            reject(lambda:s.verified(key),'missing_current_reference')
        elif case=='composite':
            ref = call('select_contact',**cam,index=1)['contact_ref']
            p = call('prepare_grasp_preview',snapshot_id=sid,view='d415',index=1)['options'][0]
            # Deliberate failure after B selection. No artificial physics or measured data edits.
            from unittest.mock import patch
            with patch.object(s,'prepare_grasp_preview',side_effect=ValueError('trial_exhausted')):
                reject(lambda:call('prepare_grasp_preview',snapshot_id=sid,view='d415',index=0),'trial_exhausted')
            assert s.verified(ref)[0]=='block0' and not s.focus and s.latest is None
            r = call('execute_grasp_attempt',preview_id=p['preview_id'],after_operation=0)
            assert r['status']=='completed' and s.planner.allowed=='block0'
            sid = snap()
            r = call('place_on_support',snapshot_id=sid,after_operation=1,x_m=cfg['zone'][0],y_m=cfg['zone'][1])
            print('place receipt',r['status'],s.locked)
        elif case in ('independent','curved','tight','no_top','refined','footprint'):
            # Developer witness only. No preview, planner truth or label-based pixel selection.
            from model import axes
            if case in ('curved','tight','no_top','refined','footprint'):
                # Operator's approximate box in the image. Visible bounds only.
                if case=='footprint':
                    from rua_r04a.footprint import footprint
                    obs=s.cameras_by_id[s.snap,'d415']
                    r=obs.region_evidence([470,198,553,316],s.snap,
                        measure_mask=lambda obs,mask:footprint(obs,mask,axes))
                    r.pop('region_overlay_rgb')
                    ev['calls'].append(dict(tool='developer_region_evidence',result=r))
                else:
                    r = call('visible_regions',**cam,box={'curved':[468,195,566,305],'tight':[482,230,550,304],
                     'no_top':[470,198,553,316],'footprint':[470,198,553,316],'refined':[470,198,553,316]}[case])
                item, = r['regions']
                lo,hi = np.array(item['visible_geometry']['aabb_m'])
                print('visible bounds',lo,hi)
                center = (lo+hi)/2
                target = np.r_[center[:2],hi[2]]
                R = axes@Rot.from_euler('ZX',[1.4,np.pi]).as_matrix()
                if case=='footprint':
                    f=item['measurement']
                    assert f['region_id']==item['region_id']
                    put(s.run/'footprint.json',f)
                    center=np.array(f['visible_center_m'])
                    target=center+axes[:,2]*f['visible_height_m']/2
                    # Undirected spans have two equivalent signs, but IK need not.
                    # This is a developer witness preference, not a tool default.
                    orientations=[]
                    for idx in np.argsort(f['visible_spans_m']):
                        for sign in (1,-1):
                            y=sign*np.array(f['directions'][idx])
                            z=-axes[:,2]
                            A=np.column_stack([np.cross(y,z),y,z])
                            orientations.append(A@Rot.from_rotvec([0,tilt_rad,0]).as_matrix() if tilt_rad else A)
                    print('measured',center,f['visible_spans_m'])
            else:
                R = axes@Rot.from_euler('ZX',[top['yaw']+np.pi/2,np.pi]).as_matrix()
                target = np.asarray(top['top'])
                center = s.association_center(top)
            def move(distance,holding):
                nonlocal R
                for orientation in (orientations if case=='footprint' and not s.ops else [R]):
                    c = target+axes[:,2]*distance+orientation@OFFSET
                    if tilt_rad and not s.ops:
                        # First offset along actual approach axis, same final centre.
                        c=target-.010*axes[:,2]-(distance+.010)*orientation[:,2]+orientation@OFFSET
                    plan = call('plan_center',snapshot_id=s.snap,center_base_m=c.tolist(),
                                closing_base=orientation[:,1].tolist(),approach_base=orientation[:,2].tolist())
                    print('plan',distance,orientation[:,1],plan['solution_found'],plan['dispatchable'])
                    if plan['dispatchable']:
                        R=orientation
                        break
                if not plan['dispatchable']:
                    raise ValueError('no clear local solution')
                result = call('execute_pose',snapshot_id=s.snap,after_operation=len(s.ops),
                              holding_state=holding,plan_id=plan['plan_id'])
                if result.get('status')!='completed' or s.locked:
                    raise ValueError('motion unfinished')
                snap()
            move(.071,'empty')
            if case=='refined':
                point=call('select_contact',snapshot_id=s.snap,camera='d435',pixel=[416,85])
                target=np.array(point['surface_base_m'])
            move(-.010,'empty')
            # Closest visible sample to the earlier measured point. Current view required.
            points=[]
            for camera in ['d415','d435']:
                v=s.cameras_by_id[s.snap,camera].view
                distances=np.where(v.valid,np.linalg.norm(v.xyz-target,axis=2),np.inf)
                y,x=np.unravel_index(np.argmin(distances),distances.shape)
                points.append((distances[y,x],camera,[int(x),int(y)]))
            dist,camera,pixel=min(points)
            print('observed residual m',dist,camera,pixel)
            ref=call('select_contact',snapshot_id=s.snap,camera=camera,pixel=pixel,
                     center_base_m=center.tolist())
            r=grip('close',ref['contact_ref'])
            if r.get('status')!='completed' or s.locked:
                raise ValueError('close unfinished')
            snap()
            move(.071,'candidate')
        elif case=='pose':
            T = fk(s.d)
            R = T[:3,:3]
            c = (T[:3,3]+R@OFFSET+[0,.012,.015]).tolist()
            q = Rot.from_rotvec([.12,0,0]).as_matrix()@R
            plans = []
            for a in ({},dict(closing_base=R[:,1].tolist()),
                      dict(closing_base=q[:,1].tolist(),approach_base=q[:,2].tolist())):
                r = call('plan_center',snapshot_id=sid,center_base_m=c,**a)
                print(r['mode'],r['dispatchable'],r.get('error_m'))
                plans.append(r)
            assert all(p['dispatchable'] for p in plans)
            reject(lambda:s.plan_center(sid,c,[1,0,0],[1,0,0]),'need perpendicular axes')
            result = call('execute_pose',snapshot_id=sid,plan_id=plans[2]['plan_id'],
                          after_operation=0,holding_state='empty')
            assert result['status']=='completed'
            assert call('execute_pose',snapshot_id=sid,plan_id=plans[0]['plan_id'],
                        after_operation=1,holding_state='empty')['dispatched'] is False
            for frame in ['tcp','base']:
                sid = snap()
                r = call('execute_robot_action',action='move_relative',frame=frame,snapshot_id=sid,
                         assessment=dict(holding_state='empty',reason='developer free-space fixture'),
                         after_operation=len(s.ops),translation_m=[0,.005,0],rotation_vector_rad=[.015,0,0])
                assert r['status']=='completed'
        else:
            raise ValueError(case)
    finally:
        s.close()
        put(s.run/'developer.json',ev)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    for case in sys.argv[1:]:
        witness(case)
