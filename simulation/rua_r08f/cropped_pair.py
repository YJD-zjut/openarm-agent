"""OF304. Reconstruct the public wrist images and original inspection proposals."""
import json
from io import BytesIO
import numpy as np
from PIL import Image
from general09 import patches,Body,Monitor
from model import axes,pose
from plan import mj,fk,Rot
from .field import margins,survey,fit
from .seed_probe import body
from .gap_audit import records
from .area_probe import fact
from .occlusion_probe import recorded


def frame(get,sid,cam='d435'):
    h=json.loads(get(sid+'.json'))
    color=np.asarray(Image.open(BytesIO(get(sid+cam+'.png'))))
    depth=np.load(BytesIO(get(sid+cam+'.npy')),allow_pickle=False)
    T=np.asarray(h['frames'][cam]['T_base_optical'])
    observed=patches((color,depth,T),cam)
    assert observed==json.loads(get(sid+'.surfaces.json'))[cam]
    return observed,T


def source():
    h,d,get=records('304')
    e=json.loads(get('events.json'))
    ops=json.loads(get('operations.json'))
    assert (not h['controller_isolated'] and not h['exception'] and
            h['termination']==e['termination']=='context_limit' and h['binding']['fixture']=='framed_pair')
    assert [o.get('reason') for o in ops]==['visual_target_changed',None,'wrist_visibility','wrist_visibility']
    assert [o['status'] for o in ops]==['stopped','completed','stopped','stopped']
    assert all(not o['halted'] and not o.get('execution_unknown') for o in ops)
    return d,get,ops,known_components(get,e,ops)


def known_components(get,e,ops):
    seen=[(a['turn'],a['parent'],a['cid'],a['tool'],a['args'])
          for a in map(json.loads,get('runtime.jsonl').splitlines()) if a['event']=='program_component']
    slots=[(x['i'],x['id'],u['id'],u['tool'],u['result']) for x in e['calls']
           if x['schema'] and x['tool']=='workspace' for u in x['result']['components']]
    assert len(seen)==len(set(a[2] for a in seen)) and [v[:4] for v in seen]==[v[:4] for v in slots]
    assert [v[-1]['attempt_id'] for v in slots if v[-1].get('attempt_id')]==[o['attempt_id'] for o in ops]
    assert all(not v[-1].get('execution_unknown') for v in slots)
    return [(a[0],a[3],a[4],b[4]) for a,b in zip(seen,slots,strict=True)]


def study(*,check_preview=None):
    d,get,ops,seq=source()
    cfg=json.loads(get('config.json'))
    candidates=json.loads(get('candidates.json'))
    results=[]
    for j,turn in enumerate((9,12),2):
        op=ops[j]
        assert op['stages']==['approach'] and op['partial'] and not op['alignment']['estimate']['d435']
        sid=op['observation_before']
        goal=op['intent']['preview_id']
        ask,=[r[2] for r in seq if r[0]==turn-1]
        assert ask['snapshot_id']==sid and ask['view']=='d415' and 'fit_wrist' not in ask
        wire=fact('304',str(turn)+'.wire')['messages']
        delivered=json.loads(wire[-1]['content'])['components'][0]['result']
        opt,=[v for v in delivered['options'] if v['preview_id']==goal]
        assert opt['yaw_deg']==0 and not opt['extra_inspection_move']
        _,items,_=recorded(get,sid)
        target=items[ask['index']]
        header=json.loads(get(sid+'.json'))
        _,cam=frame(get,sid)
        new=op['alignment']['snapshot_id']
        eye,T=frame(get,new)
        neighbors=[w for w in eye if np.linalg.norm(np.subtract(w['top'],target['top']))<.009
                   and np.max(abs(np.sort(w['span'])-np.sort(target['span'])))<.009]
        w,=neighbors
        assert w['edge']
        actual=Body.project_patch(target,T)
        edge=float(min(actual.min(),([640.,480.]-actual).min()))
        t=header['sim_time']
        with np.load(BytesIO(get('physics.npz')),allow_pickle=False) as state:
            k=int((state['time']<=t+1e-9).sum())-1
            lag=t-state['time'][k]
            assert -1e-9<=lag<=.010001
            qpos=state['qpos'][k].copy()
        qpos[:18]=header['joint_state']['position']
        b=body(dict(cfg,predict09=True,learn09=False),sid,qpos)
        b.monitor=Monitor()
        b.log09=lambda x:None
        b.frames={'d435':(None,None,cam)}
        assert np.allclose(fk(b.d),header['tcp_pose']['T_base_tcp'],rtol=0,atol=1e-9)
        candidate,=[v for v in candidates if v['snapshot_id']==sid and not v['rejected']
                    and v['yaw_deg']==opt['yaw_deg']]
        z=axes[:,2]
        center=np.array(target['top'])-z*getattr(b,'insertion',.010)
        R=axes@Rot.from_euler('ZX',[target['yaw'],np.pi]).as_matrix()
        q=b.planner.ik(pose(center,R),np.array(candidate['seed']))
        u=b.planner.ik(pose(center+z*.081,R),q)
        scratch=mj.MjData(b.m)
        scratch.qpos[:]=qpos
        scratch.qpos[9:16]=u
        mj.mj_forward(b.m,scratch)
        before,=margins(b,[target],fk(scratch))
        assert round(before,2)==opt['projected_border_px']
        assert not b.planner.check(b.d,[qpos[9:16],u,q,u])
        old=b.clearance(target,center,R)
        option,trials=survey(b,[target],center,R,u,q,all_heights=True)
        lateral=[]
        if option is None:
            option,lateral=fit(b,[target],center,R,u,q,all_heights=True)
        optional=None
        if option is not None:
            record,v=option
            scratch.qpos[9:16]=v
            mj.mj_forward(b.m,scratch)
            px,=margins(b,[target],fk(scratch))
            optional=dict(achieved_projection_px=px,height_m=record['rise'],
                          shift_mm=record.get('shift_mm'),joint_travel_from_u_rad=float(np.linalg.norm(v-u)))
        results.append(dict(operation=op['operation_number'],seen_turn=turn,from_snapshot=sid,
            wrist_snapshot=new,wrist_patch=w,top_discrepancy_mm=float(np.linalg.norm(
                np.subtract(w['top'],target['top']))*1000),displayed_px=opt['projected_border_px'],
            achieved_original_px=edge,actual_tcp_delta_mm=float(1000*np.linalg.norm(
                op['actual_base']['translation_m'])),neighbor_age_ms=lag*1000,
            native_height_m=old,heights=trials,lateral=lateral,alternative=optional))
        if check_preview:
            results[-1]['offered']=check_preview(b,header,ask,target,opt,u,q,center)
    return dict(source=d.name,attempts=results,scope='Exact recorded RGB-D and joint samples. '
        '10 ms neighbors used solely in offline sweep checks. No field-of-view guarantee or dispatch.')


if __name__=='__main__':
    assert __debug__
    print(json.dumps(study(),indent=1,allow_nan=False))
