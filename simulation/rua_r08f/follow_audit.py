"""Post-closure evidence for moving-surface trials. No image or truth read by policy."""
from collections import Counter
from math import dist
from statistics import median
import numpy as np
from general09 import patches
from rua_r08m.effects import read,solve,brief
from rua_r08m.foundation.balance import one
from .drift_probe import frame,force_evidence
from .follow import pixels,FIXTURES,RECENTER
from .target_track import SurfaceServo
from .upstream.steering import SteeringChannel


def replay(p,rows,stages,*,rapid=False):
    # Rebuild from *the bytes the sensing thread recorded*, with no
    # simulator, object pose, hidden intervention, label or world state.
    changes=[]
    scores=[]
    ticks=[]
    cpu=[]
    shared=[]
    for i,x in enumerate(rows):
        v=x['sample']
        if not i:
            sid,j=v['anchor'],v['index']
            initial,ts=frame(p,sid)
            a=patches(initial,'d415',members=(members:=[]))
            servo=SurfaceServo(initial,sid,j,a[j],members[j],SteeringChannel(),rapid=rapid)
            assert ts<=v['sim_s'] and not servo.channel.has_pending()
        assert sid==v['anchor'] and j==v['index']
        key=v['evidence_id']
        f,source=pixels(p,key)
        pub=source['public']
        assert source['call_id']==x['cid'] and pub['attempt_id']==x['attempt']
        assert x['sampled_ns']==source['sampled_ns']<=source['published_ns']==x['ready_ns']<=x['host_ns']
        assert pub['evidence_id']==key and pub['sim_s']==v['sim_s']
        assert stages['initial_time']<=v['sim_s']+1e-8<=stages['finished_time']+1e-8
        fresh=servo.observe(f,key,v['sim_s'])
        for k in set(fresh)|set(v):
            if k=='tracker_ms':
                continue
            if fresh.get(k)!=v.get(k):
                changes.append([i,k])
        if v.get('measured_mm') or v['status']=='invalidated':
            scores.append(dict(at_s=v['sim_s'],evidence=key,raw=v['raw'],status=v['status'],
                               measured_mm=v.get('measured_mm'),farther=v['farther'],rays=v['rays']))
        ticks.append(v['sim_s'])
        shared.append(x['shared'])
        cpu.append(v['tracker_ms'])
    if not rows:
        return dict(samples=0)
    return dict(source_snapshot=sid,index=j,samples=len(rows),from_to_s=[ticks[0],ticks[-1]],
                shared_feedback=sum(shared),tracker_ms=sum(cpu),tracker_median_ms=median(cpu),
                sensor_to_result_ms=sum((x['host_ns']-x['sampled_ns'])/1e6 for x in rows),
                raw=Counter(x['sample']['raw'] for x in rows),
                states=Counter(x['sample']['status'] for x in rows),
                measurements=scores,replay_field_differences=changes)


def audit(path,report,trace):
    def rows(event,**where):
        return [x for x in trace if x['event']==event and all(x.get(k)==v for k,v in where.items())]
    fixture=report['binding']['fixture']
    shadow=fixture=='shadow'
    assert not rows('operator_input') and not rows('operator_delivered')
    stages=read(path/'stages.json')
    attempts=[]
    covered=set()
    for op in read(path/'operations.json'):
        if op['tool']!='execute_grasp_attempt':
            continue
        a=op['attempt_id']
        old=op['visual_servo']
        assert old['shadow']==shadow
        calls=rows('surface_sample',attempt=a)
        covered.update(x['sample']['evidence_id'] for x in calls)
        assert old['samples']==len(calls)
        row=dict(attempt=a,status=op['status'],reason=op.get('reason'),profile=old)
        if calls:
            motion=one(rows('motion_interval',cid=calls[0]['cid']))
            assert motion['attempt']==a
            legs=[v for v in stages if v['label']=='approach' and
                  motion['start_s']<=v['initial_time']<motion['returned_s']]
            assert legs and all(a['finished_time']==b['initial_time'] for a,b in zip(legs,legs[1:]))
            s=legs[-1]
            row['optical']=replay(path,calls,dict(s,initial_time=legs[0]['initial_time']),
                                  rapid=fixture in RECENTER)
            assert all(motion['first_ns']<=x['host_ns']<=motion['returned_ns'] for x in calls)
            row['start_s']=motion['start_s']
            row['end_s']=motion['returned_s']
            if shadow:
                assert not old['hypothesis'] and not old['correction']
            if old['hypothesis']:
                h=one(rows('surface_hypothesis',attempt=a))
                assert h['evidence_id']==old['hypothesis']['evidence_id']
                seen=one([x for x in calls if x['sample']['evidence_id']==h['evidence_id']])
                assert seen['sample']['status']=='smooth_drift' and seen['host_ns']<=h['host_ns']
                assert seen['sample']['measured_top']==h['observed_top']
            review=old.get('reframing')
            if review and 'end_s' in review:
                prior=op['before_reframe']
                assert (fixture in RECENTER and not shadow and old['hypothesis']
                        and prior['snapshot_id']==review['snapshot'] and not prior['estimate']['d435'])
                assert review['to_px']>max(2.,review['from_px'])
                edge=read(path/(review['snapshot']+'.surfaces.json'))['d435'][review['cropped_index']]
                assert edge['edge'] and dist(edge['top'],h['observed_top'])<.009
                event=one(rows('surface_reframe',attempt=a))
                assert event['snapshot']==review['snapshot'] and h['host_ns']<event['host_ns']
                new=op.get('alignment')
                if new:
                    assert new['snapshot_id']!=review['snapshot']
                    item=new['estimate']['d435']
                    if item:
                        assert not item['edge']
                stage=one([v for v in stages if v['label']=='reframe' and v['initial_time']==review['at_s']])
                assert (review['end_s']==stage['finished_time'] and stage['slide_goal']==.044
                        and stage['retiming']['source']=='ruckig')
                start,end=[np.array(stage[k])[:3,3] for k in ('initial_tcp','actual_tcp')]
                delta=np.subtract(h['observed_top'],h['previous_top'])
                np.testing.assert_allclose(np.array(review['desired_tcp'])[:3,3]-start,delta,rtol=0,atol=1e-10)
                row['reframe']=dict(first_wrist_offset_mm=1000*dist(edge['top'],h['observed_top']),
                    actual_delta_mm=(1000*(end-start)).tolist(),tcp_error_mm=1000*dist(end-start,delta),
                    duration_including_dwell_ms=1000*(review['end_s']-review['at_s']),
                    next_snapshot=new['snapshot_id'] if new else None,
                    matched_after=bool(new and new['estimate']['d435']))
            if old['correction']:
                change=one(rows('surface_alignment',attempt=a))
                assert old['hypothesis'] and h['host_ns']<change['host_ns']<=motion['returned_ns']
                assert change['wrist_snapshot']==op['alignment']['snapshot_id']
                wrist=op['alignment']['estimate']['d435']['top']
                row['wrist_to_new_mm']=1000*dist(wrist,h['observed_top'])
                row['wrist_to_original_mm']=1000*dist(wrist,h['previous_top'])
                assert row['wrist_to_new_mm']<=9.+1e-8
            if op.get('reason')=='visual_target_changed':
                cue=one([x for x in calls if x['sample']['status']=='invalidated'])
                marker=one(rows('suffix_invalidated',component=motion['cid']))
                assert op['partial'] and not op['halted'] and op['stages']==['approach']*len(legs)
                assert not [c for c in rows('program_component',turn=motion['turn']) if c['host_ns']>cue['host_ns']]
                assert not shadow and marker['host_ns']>=motion['returned_ns']
                brake=s['braking']
                row['preemption']=dict(mode=brake['mode'],sample_s=cue['sample']['sim_s'],
                    input_to_end_ms=(motion['returned_ns']-cue['host_ns'])/1e6,
                    last_payload_after_cue_ms=(one(rows('stream_end',turn=motion['turn']))['last_payload_ns']-
                                                cue['host_ns'])/1e6,
                    brake_ms=brake.get('brake_ms'),stop_s=brake['end']['sim_s'],
                    max_joint_speed_rad_s=max(map(abs,brake['end']['dq'])))
                if 'at' in brake:
                    row['preemption']['stop_delta_mm']=1000*dist(brake['at']['tcp'],brake['end']['tcp'])
        attempts.append(row)
    assert len(covered)==len(rows('surface_sample'))
    # All physical, solver-derived evidence is joined AFTER optical replay.
    force=force_evidence(path,FIXTURES[fixture])
    result=dict(force=force,attempts=attempts,objects={})
    groups=solve(path)
    initial=report['physical']['initial_settle_s']
    end=report['cost']['sim_s']
    for name,all_frames in groups.items():
        w=[v for v in all_frames if initial-1e-8<=v['t']<end-1e-8]
        if not w:
            continue
        first=next((i for i,v in enumerate(w) if v['pad_pairs']),None)
        obj=dict(first_contact_s=w[first]['t'] if first is not None else None,
                 pre_hand_delta_mm=(1000*np.subtract(w[first if first is not None else -1]['xyz'],
                                                       w[0]['xyz'])).tolist())
        if first is not None:
            data=brief(w[first:])
            obj['from_first_contact']={k:data[k] for k in ('net_xy_mm','peak_rise_mm',
                   'both_sides_off_support_s','table_only_tail_s','tcp_withdraw_mm','tail_drift_from_end_mm')}
            obj['from_first_contact']['delta_mm']=(1000*np.subtract(w[-1]['xyz'],w[first]['xyz'])).tolist()
        result['objects'][name]=obj
    return result
