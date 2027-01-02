"""Foundation development profile. The controller and raw evidence remain untouched.

No simulation contacts, world state, applied force, paired pad measurements or
computed rigid binding flags are actor sensors. One measured right slider in m.
"""
import base64
import hashlib
from io import BytesIO
import json
from time import monotonic_ns
from uuid import uuid4
import numpy as np
from PIL import Image

from plan import fk, mj
from vision import capture, K
from backend import put
from .grip import observed_gap, summarize


# Exclude contact-derived classification as well as the direct channels. Keep
# errors, actual permission refusals and the actor's own stated holding_state.
PRIVATE = frozenset("""
    finger_contacts contacts pad_contacts current_placement_gate
    both_pad_contacts_with_registered_binding native_precondition_conjunction
    guard contact_binding_registered collision_payload_registered
    rigid_payload_registered payload_support_contact_permitted load_checked
    rigid_registered_payload_included support_contact_mode
    inference hypotheses load current_fingers joint_velocity
    contact_sample fingers anchor_fingers sampled_contacts prediction_m innovation_m
    tcp_rigid_prediction_m tcp_rigid_error_m tcp_change_rad stationary_error_m translating_error_m
""".split())


def observable(value):
    if isinstance(value, (list,tuple)):
        return [observable(v) for v in value]
    if not isinstance(value, dict):
        return value
    row={}
    for key,v in value.items():
        if key in PRIVATE:
            if key=='guard' and isinstance(v,dict) and 'locked' in v:
                row['locked']=v['locked']
            if key=='current_fingers':
                row['measured_slider_m']=v['single_slides_m'][0]
            continue
        if key in ('finger_slides_m','single_slides_m'):
            row['measured_slider_m']=v[0]
        elif key=='joint_state' and isinstance(v,dict) and len(v.get('position',[]))==18:
            row[key]={k:v[k][9:17] for k in ('name','position')}
        elif key=='joints' and isinstance(v,list) and len(v)==18:
            row['right_arm_rad']=v[9:16]
            row['measured_slider_m']=v[16]
        elif key=='source' and isinstance(v,str) and 'simulation contact flags' in v:
            row[key]='simulation encoder FK'
        elif key=='joint_slide_limits_m' or key=='slide_limits_m':
            row['single_slide_limits_m']=v[0] if v and isinstance(v[0],list) else v
        else:
            row[key]=observable(v)
    return row


def readings(T, slide):
    return dict(tcp_base_m=np.round(T[:3,3],6).tolist(),
                tcp_axes_in_base={a:np.round(T[:3,i],6).tolist() for i,a in enumerate('xyz')},
                up_in_tcp=np.round(T[2,:3],6).tolist(),
                slider_mm=round(1000*float(slide),4),
                slider_minus_close_command_mm=round(1000*(float(slide)-.012),4))


def feedback(sim,op):
    before=op['actual_before']
    after=op['actual_after']
    a=np.asarray(before['tcp_pose']['T_base_tcp'])
    b=np.asarray(after['tcp_pose']['T_base_tcp'])
    d=b[:3,3]-a[:3,3]
    # Include observed stage endpoints even if the action aborted part way.
    phases=[dict(phase=g['label'],t_s=round(g['finished_time'],6),
                 slider_mm=round(1000*g['slide_m'],4),
                 tcp_base_m=np.round(np.asarray(g['actual_tcp'])[:3,3],6).tolist())
            for g in sim.stages if g['initial_time']>=before['sim_time'] and 'finished_time' in g]
    samples=[]
    for row in reversed(sim.trace):
        if row[0]<before['sim_time']:
            break
        if row[0]<=after['sim_time']:
            samples.append((row[0],row[1][16]))
    return dict(source='Sim encoder FK and one right slider. World up is Base +Z.',
                slider_window=summarize(samples[::-1]) if samples else None,
                start_s=before['sim_time'],end_s=after['sim_time'],
                start_slider_mm=round(1000*before['slide_m'],4),
                delta_base_mm=np.round(d*1000,3).tolist(),
                delta_start_tcp_mm=np.round((a[:3,:3].T@d)*1000,3).tolist(),
                observed_end=readings(b,after['slide_m']),phases=phases,
                meaning='Nominal single slider commands close 12 mm, open 44 mm in this simulation. '
                        'Position near a command alone cannot show grip, slip, release or object identity.')


def exposure(sim, cid, attempt, when, *, cameras=('d415','d435'), observer=None):
    """Render on owning thread from a synchronous scratch FK. Never call get_robot_snapshot.

    A packet is historical evidence, not a refreshed snapshot or an execution
    capability. No observation RNG consumption on the original sensor path.
    """
    if sim.cfg.get('depth_noise') or sim.cfg.get('drop') or sim.cfg.get('mask'):
        raise ValueError('unmodelled_sensor_perturbation')
    start=monotonic_ns()
    if sim.renderer is None:
        sim.renderer=mj.Renderer(sim.m,height=480,width=640)
    d=mj.MjData(sim.m)
    d.qpos[:]=sim.d.qpos
    d.qvel[:]=sim.d.qvel
    d.time=sim.d.time
    mj.mj_forward(sim.m,d)
    tcp=fk(d).copy()
    sid=uuid4().hex
    folder=sim.run/'feedback'/sid
    folder.mkdir(parents=True)
    public=dict(evidence_id=sid,attempt_id=attempt,phase=when,operation=len(sim.ops),
                sim_s=round(float(d.time),6),**readings(tcp,d.qpos[16]))
    meta=dict(public=public,call_id=cid,run=sim.run.name,sampled_ns=start,
              q_rad=d.qpos[9:16].tolist(),T_base_tcp=tcp.tolist(),views={})
    images=[]
    for name in cameras:
        t=monotonic_ns()
        rgb,z,T=capture(sim.m,d,sim.renderer,name)
        buf=BytesIO()
        Image.fromarray(rgb).save(buf,format='PNG')
        pixels=buf.getvalue()
        (folder/f'{name}.png').write_bytes(pixels)
        cal=K[name]
        intr=np.array([[cal['fx'],0,cal['ppx']-.5],[0,cal['fy'],cal['ppy']-.5],[0,0,1.]])
        save=getattr(sim,'save_feedback_packet',np.savez_compressed)
        save(folder/f'{name}.npz',z=z,T_base_camera=T,K=intr)
        packet=(folder/f'{name}.npz').read_bytes()
        meta['views'][name]=dict(acquired_ns=t,ready_ns=monotonic_ns(),
                                packet_sha256=hashlib.sha256(packet).hexdigest(),
                                png_sha256=hashlib.sha256(pixels).hexdigest(),
                                rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
                                valid_depth=int(np.count_nonzero((z>0)&np.isfinite(z))))
        # Keep both calibrated views. Do not add together counts from different sensors.
        # Optional metrology cannot replace a visual observation or fail a motion.
        try:
            gap=observed_gap(z,intr,T,tcp,d.qpos[16],rgb)
        except (ValueError, np.linalg.LinAlgError, FloatingPointError) as exc:
            meta['views'][name]['gap_unavailable']=type(exc).__name__
        else:
            meta['views'][name]['gap']=gap
            if name=='d435':
                public['wrist_gap']={k:v for k,v in gap.items() if k not in (
                    'slider_mm','tcp_xyz_mm_p10_50_90')}
        if observer is not None and name=='d415':
            try:
                public['reprojected']=observer(rgb,z,intr,T,sid,public['sim_s'])
            except (ValueError,IndexError,TypeError,ArithmeticError) as exc:
                public['reprojection_unavailable']=type(exc).__name__
        images += [dict(type='text',text=name),dict(type='image_url',
            image_url=dict(url='data:image/png;base64,'+base64.b64encode(pixels).decode('ascii')))]
    assert sim.d.time==d.time and np.array_equal(sim.d.qpos,d.qpos)
    meta['published_ns']=monotonic_ns()
    put(folder/'source.json',meta)
    return meta,images


def check_source(run, sid):
    # Resolve episode-local evidence IDs, never arbitrary user file names.
    if type(sid)!=str or len(sid)!=32 or any(c not in '0123456789abcdef' for c in sid):
        raise ValueError('unknown feedback')
    path=run/'feedback'/sid
    meta=json.loads((path/'source.json').read_bytes())
    if meta['run']!=run.name or meta['public']['evidence_id']!=sid:
        raise ValueError('feedback identity')
    return path,meta


def recall(run,evidence_id,camera,pixels=()):
    sid=evidence_id
    path,meta=check_source(run,sid)
    if camera not in ('d415','d435') or camera not in meta['views']:
        raise ValueError('unknown camera')
    raw=(path/f'{camera}.png').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta['views'][camera]['png_sha256']:
        raise ValueError('feedback image changed')
    points=[]
    packet=(path/f'{camera}.npz').read_bytes()
    if hashlib.sha256(packet).hexdigest()!=meta['views'][camera].get('packet_sha256'):
        raise ValueError('unverified feedback RGB-D packet')
    with np.load(BytesIO(packet),allow_pickle=False) as g:
        from rua_r08f.packet import depth
        z,T,k=depth(g),g['T_base_camera'],g['K']
        for x,y in pixels:
            if not (0<=x<z.shape[1] and 0<=y<z.shape[0]):
                raise ValueError('pixel out of bounds')
            h=float(z[y,x])
            point=None
            if np.isfinite(h) and h>0:
                p=T[:3,:3]@np.linalg.solve(k,[x,y,1.])*h+T[:3,3]
                point=p.tolist()
            points.append(dict(pixel=[x,y],base_m=point))
    return dict(**meta['public'],points=points,view=camera,executed=False,action_snapshot=False,
        _images=[dict(type='text',text=f'Historical feedback {sid} {camera}'),
                 dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(raw).decode('ascii')))])
