"""OpenArm isolated sensor tap. Snapshot and execution privileges stay in Bound."""
from collections import Counter
import hashlib
import json
import time
import numpy as np
from scipy.spatial.transform import Rotation
from agent import spec
from backend import uid,put,K,fk,mj,capture
from plan import contact_name
from rua_perception.embodied import touch_summary
from rua_perception.observation import Identity,Observation
from rua_g2.episode import General,Bound
from rua_r04.stream import Stream


class Live(Bound):
    stream=None
    period_s=.25  # diagnostic capture profile, no joint or execution limit
    def watch(self,snapshot_id,camera,pixel,views):
        self.current(snapshot_id)
        if not views or len(set(views))!=len(views) or not set(views)<=set(K):
            raise ValueError('views')
        seed=self.cameras_by_id[snapshot_id,camera]
        token=uid()
        stream=Stream(self.memory,token,seed,pixel,run=self.run.name)
        return self.activate_stream(stream,views)

    def watch_cameras(self,views,snapshot_id=None):
        if snapshot_id is not None:self.current(snapshot_id)
        token=uid()
        stream=Stream(self.memory,token,None,None,run=self.run.name,body_id='openarm_v1_sim',frame='base')
        return self.activate_stream(stream,views)

    def activate_stream(self,stream,views):
        if not views or len(set(views))!=len(views) or not set(views)<=set(K):
            raise ValueError('views')
        if self.stream:
            self.stream.receipt('subscription_replaced','superseded',self.d.time)
        token=stream.reference
        self.__dict__.setdefault('subscriptions',{})[token]=stream
        self.stream=stream
        self.watch_views=tuple(views)
        self.next_s=self.d.time
        self.sample()
        return dict(reference=token,period_sim_s=self.period_s,views=views,
                    initial=self.summary(),source='image archive' if stream.hsv is None else 'appearance only',
                    replaces_previous=True)

    def sample(self):
        # Post-state forward evaluated on a private copy, not a second physics writer.
        start=time.monotonic_ns()
        if self.renderer is None:
            self.renderer=mj.Renderer(self.m,height=480,width=640)
        if not hasattr(self,'sensor_data'):
            self.sensor_data=mj.MjData(self.m)
            self.stream_dir=self.run/'stream'
            self.stream_dir.mkdir()
        d=self.sensor_data
        d.qpos[:]=self.d.qpos
        d.qvel[:]=self.d.qvel
        d.ctrl[:]=self.d.ctrl
        d.time=self.d.time
        mj.mj_forward(self.m,d)
        tcp=fk(d)
        flags=touch_summary([(contact_name(self.m,c.geom1),contact_name(self.m,c.geom2)) for c in d.contact])
        sid=uid()
        b=dict(state_id=sid,body_id='openarm_v1_sim',frame='base',time_s=float(d.time),
               tcp_m=tcp[:3,3].tolist(),quat_xyzw=Rotation.from_matrix(tcp[:3,:3]).as_quat().tolist(),
               finger_slides_m=d.qpos[16:18].tolist(),joints=d.qpos[:18].tolist(),
               finger_contacts=flags,operation_count=len(self.ops))
        self.memory.record_body(b)
        for name in self.watch_views:
            ns=time.monotonic_ns()
            rgb,z,T=capture(self.m,d,self.renderer,name)
            k=K[name]
            intr=np.array([[k['fx'],0,k['ppx']-.5],[0,k['fy'],k['ppy']-.5],[0,0,1.]])
            obs=Observation(Identity(sid,sid,name,d.time,'base','openarm_sim_rgbd'),rgb,z,intr,T,b)
            self.memory.attach(obs)
            packet=self.stream_dir/(sid+name+'.npz')
            save=getattr(self,'save_stream_packet',np.savez_compressed)
            save(packet,rgb=rgb,z=z,K=intr,T=T,body=json.dumps(b),capture_ns=ns)
            event=self.stream.ingest(obs,ns,flags)
            event.update(evidence='sha256:'+hashlib.sha256(packet.read_bytes()).hexdigest(),
                         file=packet.name,sensor_ready_ns=event.pop('published_ns'))
            self.publish(event)
            # Measurement and archive remain; no unbounded resident RGB-D history.
            self.memory._observations.pop((sid,name))
        self.next_s=self.d.time+self.period_s
        self.sample_ns=getattr(self,'sample_ns',0)+time.monotonic_ns()-start

    def publish(self,event):
        event['published_ns']=time.monotonic_ns()
        with (self.run/'stream.jsonl').open('a') as f:
            print(json.dumps(event,allow_nan=False),file=f)
        self.stream.log[-1].update(event)

    def _integrate(self):
        # Prior transition already checked by Sim.step; no change to integrator ordering.
        if self.stream and self.d.time+1e-10>=self.next_s:
            self.sample()
        super()._integrate()

    def summary(self):
        r=self.stream
        def brief(e):
            return {k:e[k] for k in ('revision','camera','time_s','status','visible_m','relative_tcp_m',
                                       'identity','inference','prediction_m','innovation_m','contacts','load','delta_m','state_id')}
        history={}
        for camera in r.latest:
            rows=[e for e in r.log if e['camera']==camera]
            history[camera]=dict(samples=len(rows),first_revision=rows[0]['revision'],last_revision=rows[-1]['revision'],span_s=[rows[0]['time_s'],rows[-1]['time_s']],
                                 counts=dict(Counter(e['status'] for e in rows)),
                                 hypotheses=dict(Counter(e['inference'] for e in rows)))
        return dict(history=history,cursor=len(r.log),latest=[dict(brief(e),historical=e['time_s']!=self.d.time or
                     e['invalidated_by'] is not None) for e in r.latest.values()],
                    receipt=r.receipts[-1] if r.receipts else None)

    def read_stream(self,reference,after=None):
        r=getattr(self,'subscriptions',{}).get(reference)
        if r is None:raise ValueError('unknown_reference')
        if after is None and r is self.stream:return self.summary()
        return r.read(self.d.time,0 if after is None else after)


class Active(General):
    sim_class=Live
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        camera=dict(type='string',enum=['d415','d435'])
        text=dict(type='string')
        for item in tools:
            if item['function']['name']=='check_motion':
                item['function']['description']+=' 以当前关节FK计算。返回query_basis与旧图引用是否仍有效，几何可行不等于派发许可。'
        tools.extend([
            spec('watch_pixel','可选。用当前快照有彩像素为线索，在运动中采集指定相机。替换上个活动订阅。颜色相近可能混淆，无法确认身份或承载。无运动权限。',
                 dict(snapshot_id=text,camera=camera,pixel=dict(type='array',items=dict(type='integer'),minItems=2,maxItems=2),
                      views=dict(type='array',items=camera,minItems=1,uniqueItems=True)),['snapshot_id','camera','pixel','views']),
            spec('read_watch','按引用读取最近的可见部分位置和相对TCP向量（Base米）或从after游标取事件。不会触发动作。历史不是当前状态。',
                 dict(reference=text,after=dict(type='integer',minimum=0)),['reference'])])
        return cfg,tools,prompt,budget

    def call(self,s,n,a,ev):
        if n=='check_motion':
            result=super().call(s,n,a,ev)
            sid=a.get('snapshot_id')
            valid=False
            if sid is not None:
                try:
                    s.current(sid)
                    valid=True
                except ValueError:
                    pass
            return dict(result,query_basis=dict(sim_s=float(s.d.time),operation_count=len(s.ops),
                        tcp_base_m=fk(s.d)[:3,3].tolist(),source='current encoder FK, not historical image pose'),
                        requested_snapshot=sid,snapshot_valid_for_dispatch=valid,
                        current_snapshot=s.snap,executed=False,
                        meaning='IK/collision result only; actual dispatch independently checks references, identity and protection')
        if n in ('watch_pixel','read_watch'):
            try:return (s.watch if n=='watch_pixel' else s.read_stream)(**a)
            except (ValueError,KeyError) as exc:return dict(error=str(exc),dispatched=False)
        before=len(s.ops)
        out=super().call(s,n,a,ev)
        if out.get('reason')=='wrist_visibility' and len(s.ops)>before:
            # The failed match is not a claim that the wrist image is empty.
            sid=s.ops[-1].get('alignment',{}).get('snapshot_id')
            if sid and sid in getattr(s,'surfaces',{}):
                # dispatch invalidates snap even when this internal inspection stops.
                wrist=s.surfaces[sid]['d435']
                out=dict(out,wrist_evidence=dict(snapshot_id=sid,observed_surfaces=len(wrist),
                    cropped=sum(bool(v.get('edge')) for v in wrist),
                    meaning='no unique accepted complete surface match; visibility and identity unresolved'))
        if n=='select_contact' and out.get('contact_ref'):
            out=dict(out,center_hypothesis_present=out.get('assumed_center_base_m') is not None,
                     scope='current snapshot only; close needs a centre hypothesis and an independent guard check')
        if s.stream and len(s.ops)>before:
            s.stream.receipt(len(s.ops),out.get('status','unknown'),s.d.time)
            if not s.locked and out.get('status')=='completed':s.sample()
            out=dict(out,observations=s.summary())
        return out
