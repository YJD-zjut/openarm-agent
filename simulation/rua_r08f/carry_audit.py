"""After closure only. Join typed preemption, actual requests, and solver data."""
from math import dist
import json
import numpy as np
from rua_r08m.foundation.balance import read,one
from rua_r08m.effects import solve
from .carry_change import TEXT,STOP
from .fixtures import LIVE_CARRY


def places(report,point):
    # A projected sphere enclosing the complete compiled box at ANY yaw
    # and roll. Positive margin certifies a clear point. Negative is unknown.
    from model import make,mj
    m=make(report['binding']['config'])
    out=[]
    for w in report['physical']['periods']:
        if w['period']=='post_eval':
            continue
        bounds={}
        for name,row in w['objects'].items():
            g=m.geom(name)
            assert int(g.type[0])==int(mj.mjtGeom.mjGEOM_BOX) and not np.any(g.pos)
            radius=float(np.linalg.norm(g.size))
            gap=dist(row['xyz_last'][:2],point)
            bounds[name]=dict(xyz=row['xyz_last'],radius_upper_m=radius,
                               center_gap_mm=gap*1000,clearance_lower_mm=(gap-radius)*1000)
        out.append(dict(period=w['period'],end_s=w['end'],objects=bounds,
                        clear_certified=all(r['clearance_lower_mm']>0 for r in bounds.values())))
    return out


def custody(path,start,stop,until):
    result={}
    for name,rows in solve(path).items():
        def measure(a,b):
            part=[r for r in rows if a-1e-8<=r['t']<b-1e-8]
            assert len(part)==round((b-a)*1e3)
            held=[r for r in part if r['pad_pairs']==2 and not r['table'] and not r['n_other']]
            if not part:return None
            offset=np.asarray([v['xyz'] for v in part])-np.asarray([v['tcp'] for v in part])
            return dict(solves=len(part),both_sides_only=len(held),
                        table=sum(bool(r['table']) for r in part),xyz_last=part[-1]['xyz'],
                        change_in_vertical_offset_mm=1000*float(offset[-1,2]-offset[0,2]),
                        vertical_offset_range_mm=1000*float(np.ptp(offset[:,2])))
        result[name]=dict(transfer=measure(start,stop),before_lower=measure(stop,until))
    return result


def audit(path,job,report,trace):
    def rows(event,**filters):
        return [r for r in trace if r['event']==event and all(r.get(k)==v for k,v in filters.items())]
    fixture=report['binding']['fixture']
    kind=LIVE_CARRY.get(fixture,fixture)
    msg=TEXT[kind]
    out=dict(kind=kind,received=False,delivered=False,
             scope='Synthetic user in isolated simulation. Camera feedback, physics time and wall time differ.')
    if not rows('carry_input'):
        assert not rows('operator_delivered') and not rows('carry_interrupted') and not rows('carry_resumed')
        return out
    cue=one(rows('carry_input'))
    t,cid=cue['turn'],cue['cid']
    commit=one(rows('program_component',cid=cid))
    motion=one(rows('motion_interval',cid=cid))
    args=commit['args']
    point=[args['x_m'],args['y_m']]
    assert cue['kind']==kind and cue['message']==msg and commit['turn']==motion['turn']==t
    assert motion['tool']==commit['tool']=='place_on_support' and motion['args']==args
    assert motion['first_ns']<=cue['host_ns']<=motion['last_ns']<=motion['returned_ns']
    stages=read(path/'stages.json')
    when=cue['state']['sim_s']
    leg=one([s for s in stages if s['label']=='carry' and
             s['initial_time']<when<=s.get('finished_time',motion['returned_s'])+1e-8])
    start=leg['initial_time']
    assert abs(when-start-cue['period_s'])<1e-8 and abs(when*1000-cue['tick'])<1e-6
    old=one([o for o in read(path/'operations.json') if o['operation_number']==cue['operation']])
    assert old['attempt_id']==cue['attempt']==motion['attempt'] and motion['operation']==cue['operation']
    def wire(j):
        return read(job/'requests'/f'{j}.wire')['messages']
    assert all(v.get('content')!=msg for v in wire(t))
    end=motion['returned_s']
    pending=one(rows('stream_end',turn=t))['last_payload_ns']-cue['host_ns']
    out.update(received=True,turn=t,cid=cid,operation=cue['operation'],old_xy=point,stage_start_s=start,
               cue_s=when,end_s=end,input_to_response_ms=(motion['returned_ns']-cue['host_ns'])/1e6,
               input_before_last_payload_ms=pending/1e6,prefix=bool(rows('prefix_admitted',cid=cid)),
               old_stages=old['stages'],status=old['status'],reason=old.get('reason'),
               old_point=places(report,point))
    if kind=='redirect_carry':
        mark=one(rows('suffix_invalidated',component=cid))
        assert mark['parent']==commit['parent'] and mark['host_ns']>=motion['returned_ns']
        assert not [v for v in rows('program_component',turn=t) if v['host_ns']>cue['host_ns']]
        assert not any(k in old['stages'] for k in ('lower','release','withdraw_vertical','withdraw'))
        if rows('carry_interrupted'):
            stop=one(rows('carry_interrupted'))
            assert (stop['cid']==cid and stop['state']['sim_s']==end==leg['finished_time']
                    and stop['slide_command_m']==cue['slide_command_m']==leg['slide_goal']
                    and cue['host_ns']<=stop['host_ns']<=motion['returned_ns'])
            assert old['partial'] and not old['halted'] and old['status']=='stopped' and old['reason']==STOP
            assert old['stages'][-1]=='carry' and old['refresh_required']
            out.update(stopped_before_lower=True,old_suffix_dispatched=0,
                       input_to_stop_wall_ms=(stop['host_ns']-cue['host_ns'])/1e6,
                       input_to_stop_sim_ms=(end-when)*1e3,slide_m=stop['state']['slide_m'],
                       stop_speed_rad_s=max(map(abs,stop['state']['dq'])))
        else:
            assert old['status']=='stopped' and old['reason']!=STOP
    else:
        assert not rows('carry_interrupted') and not rows('suffix_invalidated',component=cid)
    if rows('operator_delivered'):
        delivery=one(rows('operator_delivered'))
        j=delivery['turn']
        assert j>t and delivery['message']==msg and motion['returned_ns']<=delivery['host_ns']
        if (job/'requests'/f'{j}.wire').exists():
            assert delivery['host_ns']<=one(rows('actor_submit',turn=j))['host_ns']
            body=wire(j)
            assert body[-1]==dict(role='user',content=msg) and sum(v.get('content')==msg for v in body)==1
            tool=one([v for v in body if v.get('tool_call_id')==commit['parent']])
            value=one([v['result'] for v in json.loads(tool['content'])['components'] if v['id']==cid])
            assert value['attempt_id']==old['attempt_id']
            out.update(delivered=True,next_actor=j,visible_receipt={k:value.get(k) for k in
                       ('status','reason','partial','refresh_required','stages','operation_number')})
    boundary=next((w['end'] for w in report['physical']['periods']
                   if w['start']<=when<w['end']),report['cost']['sim_s'])
    transfer_end=leg.get('finished_time',end)
    lower=next((x['initial_time'] for x in stages if x['label']=='lower'
                and transfer_end-1e-8<=x['initial_time']<boundary),boundary)
    out['custody']=custody(path,start,transfer_end,lower)
    movement=[r for r in rows('motion_interval') if r['turn']>t and r.get('first_ns')
              and r['start_s']<boundary-1e-8]
    if movement and out.get('stopped_before_lower'):
        action=movement[0]
        resume=one(rows('carry_resumed'))
        assert action['cid']==resume['cid'] and action['turn']==resume['turn']
        assert action['first_ns']<=resume['host_ns']<=action['returned_ns']
        assert resume['timing']['kind']=='user_steer'
        next_op=one([o for o in read(path/'operations.json') if o['attempt_id']==action['attempt']])
        out['resumed']=dict(turn=action['turn'],tool=action['tool'],args=action['args'],
            operation=action['operation'],status=next_op['status'],reason=next_op.get('reason'),
            new_snapshot=bool(next_op.get('observation_before')
                               and next_op.get('observation_before')!=old.get('observation_before')
                               and next_op.get('observation_before')==action['args'].get('snapshot_id')),
            steering_telemetry=resume['timing'],integration_gap_s=action['start_s']-end,
            wall_gap_s=(action['first_ns']-motion['returned_ns'])*1e-9,
            cue_to_motion_wall_ms=(action['first_ns']-cue['host_ns'])*1e-6)
    return out
