"""Read-only access to recorded motion views. Does not issue action snapshots."""
import base64
import hashlib
import json
from io import BytesIO
from time import monotonic_ns

import numpy as np
from PIL import Image

from agent import spec
from rua_perception.observation import Identity, Observation
from rua_r04.live import Active
from rua_r04.stream import digest


def frame(s, reference, revision):
    stream=getattr(s,'subscriptions',{}).get(reference)
    if stream is None or type(revision)!=int or not 1<=revision<=len(stream.log):
        raise ValueError('unknown_reference_or_revision')
    e=stream.log[revision-1]
    cam,sid=e['camera'],e['state_id']
    if cam not in ('d415','d435') or not isinstance(sid,str) or not sid.isalnum():
        raise ValueError('wrong_archive_identity')
    if (e['reference']!=reference or e['revision']!=revision or e['run']!=s.run.name
            or e['file']!=sid+cam+'.npz' or e['snapshot_id']!=sid):
        raise ValueError('wrong_archive_identity')
    raw=(s.stream_dir/e['file']).read_bytes()
    if e['evidence']!='sha256:'+hashlib.sha256(raw).hexdigest():
        raise ValueError('archive_integrity')
    with np.load(BytesIO(raw),allow_pickle=False) as packet:
        body=json.loads(str(packet['body']))
        if type(e['time_s']) not in (int,float) or not np.isfinite(e['time_s']) or body.get('time_s')!=e['time_s']:
            raise ValueError('wrong_observation_time')
        if (int(packet['capture_ns'])!=e['captured_ns'] or body['body_id']!=e['body_id'] or
                body['frame']!=e['frame'] or body['tcp_m']!=e['tcp_m']):
            raise ValueError('wrong_capture')
        if 'z' in packet and 'z_delta_u32le_planes_v1' not in packet and 'z_raw_sha256' not in packet:
            z=packet['z']
        else:
            from rua_r08f.packet import depth
            z=depth(packet)
        obs=Observation(Identity(sid,sid,cam,e['time_s'],e['frame'],e['source']),
                        packet['rgb'],z,packet['K'],packet['T'],body)
    if digest(obs)!=e['calibration_sha256']:
        raise ValueError('wrong_calibration')
    return e,obs


class History(Active):
    system=Active.system+(
        ' 普通get_robot_snapshot只采调用时刻，后台默认不保存运动期原始帧。'
        '可选watch_camera录整幅、watch_pixel录图并追踪有彩线索；read_watch查记录游标和采样时段，'
        'read_watch_images按revision回看实际原图。工具返回后物理状态可能已变，历史图不授权动作。'
        '是否订阅、选哪个视角、是否回看及如何使用证据由你判断。')
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        camera=dict(type='string',enum=['d415','d435'])
        ref=dict(type='string',minLength=1)
        rev=dict(type='integer',minimum=1)
        tools.extend([
            spec('watch_camera','可选。从现在起订阅原始相机帧，无须先拍快照或指定目标。替换原订阅。'
                 '每0.25仿真秒及确认完成时采样，可用read_watch_images回看。只记录，不运动。',
                 dict(snapshot_id=ref,views=dict(type='array',items=camera,minItems=1,uniqueItems=True)),
                 ['views']),
            spec('read_watch_images','只读。按订阅reference和选定的revision列表回看运动中原图。'
                 '两种订阅都支持。revision从1起按采集顺序计，两相机同刻各占一个。'
                 '可选pixel=[x,y]查对应原像素的深度与Base点。历史证据不授权动作。',
                 dict(reference=ref,revisions=dict(type='array',items=rev,uniqueItems=True,minItems=1),
                      pixel=dict(type='array',items=dict(type='integer',minimum=0),minItems=2,maxItems=2)),
                 ['reference','revisions']),
            spec('stop_watch','停止指定订阅后续采集，已有帧仍可读。不会停止或发起机器人动作。',
                 dict(reference=ref),['reference'])])
        return cfg,tools,prompt,budget

    def call(self,s,n,a,ev):
        if n not in ('watch_camera','read_watch_images','stop_watch'):
            return super().call(s,n,a,ev)
        try:
            if n=='watch_camera':
                return s.watch_cameras(**a)
            token=a['reference']
            if n=='stop_watch':
                if s.stream is None or s.stream.reference!=token:
                    raise ValueError('not_active')
                s.stream.receipt('subscription_ended','ended',s.d.time)
                s.stream=None
                return dict(reference=token,recording=False)
            records=[]
            packets=[]
            for rev in a['revisions']:
                e,obs=frame(s,token,rev)
                data={k:e[k] for k in ('revision','camera','time_s','evidence','captured_ns',
                                        'state_id','frame','tcp_m','quat_xyzw','contacts','status')}
                if 'pixel' in a:
                    x,y=a['pixel']
                    obs.region([x,y,x+1,y+1])
                    data.update(pixel=[x,y],rgb=obs.rgb[y,x].tolist(),point_m=None,depth_m=None)
                    if obs.view.valid[y,x]:
                        data.update(point_m=obs.view.xyz[y,x].tolist(),depth_m=float(obs.view.depth[y,x]))
                buf=BytesIO()
                Image.fromarray(obs.rgb).save(buf,format='PNG')
                label=f"Recorded {e['camera']} / revision {rev} / {e['time_s']:.6f} simulation s"
                encoded=base64.b64encode(buf.getvalue()).decode('ascii')
                packets.extend([dict(type='text',text=label),dict(type='image_url',
                              image_url=dict(url='data:image/png;base64,'+encoded))])
                records.append(data)
            # Temporary payload removed before tool result is written, preserving raw wire.
            return dict(reference=token,frames=records,new_observation=False,action_snapshot=False,
                        read_ns=monotonic_ns(),_images=packets)
        except (ValueError,IndexError,KeyError,OSError) as error:
            return dict(error=str(error),dispatched=False)

    def images_for(self,s,n,a,result):
        return result.pop('_images',[]) if n=='read_watch_images' else []
