"""Reconcile only closed simulation jobs. Never feeds controller state back to policy."""
from math import dist
import numpy as np
from rua_r08m.foundation.balance import read,one


def audit(path,job,report,trace):
    from .steering import TEXT,DELAY_MS
    def rows(event,**filter):
        return [v for v in trace if v['event']==event and all(v.get(k)==x for k,x in filter.items())]
    fixture=report['binding']['fixture']
    result=dict(kind=fixture,received=False,delivered=False)
    if fixture=='redirect_routed':
        fixture='redirect_short'
    if not rows('operator_input'):
        assert not rows('operator_delivered') and not rows('suffix_invalidated')
        return result
    event=one(rows('operator_input'))
    t=event['turn']
    msg=TEXT[fixture]
    assert event['message']==msg and event['kind']==fixture
    assert event['expected_ms']==450+DELAY_MS==round(event['state']['sim_s']*1e3)
    cid=event['cid']
    motion=one(rows('motion_interval',cid=cid))
    seal=one(rows('stream_end',turn=t))
    assert motion['first_ns']<=event['host_ns']<=motion['returned_ns']
    assert motion['start_s']<event['state']['sim_s']<=motion['returned_s']
    assert motion['operation']==event['operation']
    commit=one(rows('program_component',cid=cid))
    wire=read(job/'requests'/f'{t}.wire')
    assert not any(v.get('content')==msg for v in wire['messages'])
    old=one([v for v in report['controller'] if v['number']==event['operation']])
    assert old['attempt']==motion['attempt']
    result.update(received=True,turn=t,stage=event['stage'],operation=event['operation'],
                  arm_start_s=motion['start_s'],input_s=event['state']['sim_s'],
                  old_return_s=motion['returned_s'],early_rpc=bool(rows('prefix_admitted',cid=cid)),
                  input_before_last_payload_ms=(seal['last_payload_ns']-event['host_ns'])/1e6,
                  input_to_rpc_end_ms=(motion['returned_ns']-event['host_ns'])/1e6)
    if fixture in ('redirect','redirect_short'):
        mark=one(rows('suffix_invalidated',component=cid))
        assert mark['parent']==commit['parent'] and mark['host_ns']>=motion['returned_ns']
        assert not [v for v in rows('program_component',turn=t) if v['host_ns']>event['host_ns']]
        result['remaining_components_committed']=0
    else:
        assert not rows('suffix_invalidated') and not rows('approach_interrupted')
    if rows('operator_delivered'):
        delivery=one(rows('operator_delivered'))
        j=delivery['turn']
        assert j>t and delivery['message']==msg
        assert motion['returned_ns']<=delivery['host_ns']<=one(rows('actor_submit',turn=j))['host_ns']
        wirefile=job/'requests'/f'{j}.wire'
        if wirefile.exists():
            body=read(wirefile)['messages']
            assert body[-1]==dict(role='user',content=msg)
            assert sum(v.get('content')==msg for v in body)==1
            receipt=one([m for m in body if m.get('tool_call_id')==commit['parent']])
            if fixture in ('redirect','redirect_short'):
                import json
                value=json.loads(receipt['content'])
                assert any(x['id']==cid and x['result'].get('attempt_id')==old['attempt']
                           for x in value['components'])
            result.update(delivered=True,next_actor=j,
                          input_to_next_request_ms=(report['history'][j]['submit_ns']-event['host_ns'])/1e6)
        result['next_commands']=[v['tool'] for v in rows('program_component',turn=j)]
        next_write=next((v for v in rows('motion_interval') if v['turn']>=j and v.get('first_ns')),None)
        if next_write:
            result['input_to_next_motion_ms']=(next_write['first_ns']-event['host_ns'])/1e6
            result['next_motion_turn']=next_write['turn']
    if not rows('approach_interrupted'):
        return result
    interrupted=one(rows('approach_interrupted'))
    stage=one([x for x in read(path/'stages.json') if 'braking' in x])
    brake=stage['braking']
    end=brake['end']
    assert fixture in ('redirect','redirect_short') and interrupted['state']==end
    assert old['status']=='stopped' and old['partial'] and not old['halted']
    assert old['reason']=='approach_interrupted_for_new_instruction'
    assert stage['label']=='approach' and stage['finished_time']==end['sim_s']==motion['returned_s']
    assert np.allclose(end['tcp'],np.array(stage['actual_tcp'])[:3,3],rtol=0,atol=1e-10)
    info=dict(mode=brake['mode'],max_joint_speed_rad_s=max(map(abs,end['dq'])),
              tracking_rad=float(np.max(np.abs(np.subtract(end['ctrl'],end['q'])))),
              end_s=end['sim_s'],start_to_input_mm=1000*dist(event['state']['tcp'],np.array(stage['initial_tcp'])[:3,3]),
              input_to_end_mm=1000*dist(event['state']['tcp'],end['tcp']),
              distance_to_old_goal_mm=1000*dist(end['tcp'],np.array(stage['nominal_tcp'])[:3,3]))
    assert info['tracking_rad']<=.012
    if brake['mode']=='profile':
        accepted=one(rows('brake_accepted'))
        assert event['host_ns']<=accepted['host_ns']<=interrupted['host_ns']<=motion['returned_ns']
        assert brake['at']==event['state'] and brake['park']==end['ctrl']
        assert all(k in brake and v==brake[k] for k,v in accepted.items() if k not in ('event','run','host_ns'))
        assert brake['tick']+brake['brake_ms']<stage['duration_ms']
        assert round(1000*(end['sim_s']-stage['initial_time']))==brake['tick']+brake['brake_ms']+450
        assert brake['sweep_nodes']==brake['brake_ms']+2
        with np.load(path/'physics.npz') as a:
            hold=np.where((a['time']>end['sim_s']-.450)&(a['time']<end['sim_s']+1e-10))[0]
            assert len(hold)==45
            assert (a['ctrl'][hold,8:15]==brake['park']).all()
            info['last_100ms_joint_range_rad']=float(np.ptp(a['qpos'][hold[-10:],9:16],axis=0).max())
        info.update(brake_ms=brake['brake_ms'],fraction=brake['fraction'],sweep_nodes=brake['sweep_nodes'],
                    input_to_checked_ms=(accepted['host_ns']-event['host_ns'])/1e6,
                    nominal_ms=stage['duration_ms'],command_ms=brake['tick']+brake['brake_ms'])
    result['stop']=info
    return result
