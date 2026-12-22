"""Optional evidence queries over existing measurements. No truth, capture or action."""
import copy,math
from rua_r04b.review import info
from rua_r04b.review_trial import Review
from agent import spec

def window(sim,start_s,end_s,cameras=None):
    if not all(type(x) in (float,int) and math.isfinite(x) for x in (start_s,end_s)) or start_s>end_s:
        raise ValueError('invalid interval')
    if cameras is not None and (not cameras or len(set(cameras))!=len(cameras) or set(cameras)-{'d415','d435'}):
        raise ValueError('invalid cameras')
    rows=[info(sim,*key) for key in sim.cameras_by_id if cameras is None or key[1] in cameras]
    rows=[dict(r,kind='snapshot') for r in rows]
    for reference,stream in getattr(sim,'subscriptions',{}).items():
        for index,event in enumerate(stream.log,1):
            if (event['reference']!=reference or event['revision']!=index or
                    event['run']!=sim.run.name or event['snapshot_id']!=event['state_id']):
                raise ValueError('recorded observation identity mismatch')
            if cameras is not None and event['camera'] not in cameras:continue
            rows.append(dict(snapshot_id=event['snapshot_id'],state_id=event['state_id'],camera=event['camera'],
                sim_s=event['time_s'],reference=reference,revision=index,kind='recorded_view',
                source=event['source'],captured_ns=event['captured_ns']))
    latest=max((r['sim_s'] for r in rows),default=None)
    current=None if not hasattr(sim,'d') else float(sim.d.time)
    rows=sorted((r for r in rows if start_s<=r['sim_s']<=end_s),key=lambda r:(r['sim_s'],r['snapshot_id'],r['camera'],r['kind']))
    return dict(requested_interval_s=[start_s,end_s],index_as_of_sim_s=current,latest_available_sample_s=latest,
                requested_interval_extends_into_future=None if current is None else end_s>current,frames=rows,sampling='existing snapshots and recorded views; no inferred coverage',
                continuous_coverage=None,new_capture=False,executed=False,
                meaning='No frame does not establish no event. A returned index does not establish image delivery or use.')

def embodied(sim,snapshot_id):
    observations=[info(sim,snapshot_id,cam) for sid,cam in sim.cameras_by_id if sid==snapshot_id]
    if not observations:raise ValueError('unknown snapshot')
    body=sim.memory.body(snapshot_id)['measurement']
    # Explicit allowlist of the already exposed measurements, no simulator object truth.
    keys=('state_id','body_id','frame','time_s','tcp_m','quat_xyzw','velocity_m_s','joints','joint_velocity','finger_slides_m','finger_contacts')
    measurement={k:copy.deepcopy(body[k]) for k in keys if k in body}
    return dict(observation_sources=observations,measurement=measurement,
                estimate=dict(object_identity=None,carrying=None,world_object_pose=None),
                command=None,new_capture=False,executed=False,
                semantics='Measured body at the referenced capture. Contact does not establish identity, load or task completion; command history is not inferred.')

class EvidenceView(Review):
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        api.extend([
            spec('observation_window','查询自行指定仿真时间范围的已有稀疏观测索引；不补拍、不证明连续覆盖。',
                 dict(start_s=dict(type='number'),end_s=dict(type='number'),cameras=dict(type='array',items=dict(type='string',enum=['d415','d435']),minItems=1,uniqueItems=True)),['start_s','end_s']),
            spec('embodied_evidence','查询给定快照同步身体测量和未知项；不推断夹持身份或任务成功。',dict(snapshot_id=dict(type='string',minLength=1)),['snapshot_id'])])
        return cfg,api,prompt,budget
    def call(self,s,n,a,ev):
        try:
            if n=='observation_window':return window(s,**a)
            if n=='embodied_evidence':return embodied(s,**a)
        except (ValueError,KeyError,TypeError) as exc:return dict(error=str(exc),dispatched=False)
        return super().call(s,n,a,ev)
