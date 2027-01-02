"""Rebuild landing observations from source photographs, never from the force log."""
import json
from rua_r08m.effects import read
from rua_r08m.foundation.balance import one
from .fixtures import CROSSING,AREA_CROSSING,JOURNAL_CROSSING,LEVEL,DEPTH,OPTIONS,SPAN,HEIGHT,WAIT,RAMP,SERVO
from .drift_probe import frame
from .follow import pixels
from .landing_view import LandingView
from .cell_view import exact
from .carry_change import SURFACE_STOP,AREA_STOP


def observed(path,trace,*,area=False,history=False,report_tracks=False,depth=False):
    stages=read(path/'stages.json')
    ops=read(path/'operations.json')
    results=[]
    for m in trace:
        if m['event']!='motion_interval' or m['tool']!='place_on_support' or not m.get('attempt'):
            continue
        op=one([r for r in ops if r['attempt_id']==m['attempt']])
        if 'carry' not in op['stages']:continue
        rows=[r for r in trace if r['event']=='landing_sample' and r['cid']==m['cid']]
        cmd=one([r for r in trace if r['event']=='program_component' and r['cid']==m['cid']])
        args=m['args']
        sid=args['snapshot_id']
        if m.get('remeasurement'):
            reco=one([x for x in trace if x['event']=='photo_rechecked' and x['cid']==m['cid']])
            assert exact(m['requested'],cmd['args']) and not reco['refusal']
            assert exact(cmd['args']['snapshot_id'],reco['basis']['previous'])
            assert sid==reco['basis']['current'] and exact(args,dict(cmd['args'],snapshot_id=sid))
        else:
            assert exact(cmd['args'],args)
        assert exact(op['intent'],args) and op['observation_before']==sid
        start=m['start_s']
        leg=one([s for s in stages if s['label']=='carry' and s['initial_time']==start])
        f,at=frame(path,sid)
        assert at==start and op['operation_number']==m['operation']
        xy=[args['x_m'],args['y_m']]
        if area:
            from .landing_area import LandingArea
            watch=LandingArea(f,sid,at,leg['initial_tcp'],xy,leg['nominal_tcp'])
            if history:
                from .scene_history import History,read_png
                watch.history=History(watch,f,at,report_tracks=report_tracks)
        else:
            watch=LandingView(f,sid,at,leg['initial_tcp'],xy)
        if depth:
            from .landing_depth import LandingDepth,supplement
            branch=LandingDepth.bind(lambda key:(path/key).read_bytes(),path.name,
                ops[:m['operation']-1],stages,f,sid,at,leg['initial_tcp'],leg['nominal_tcp'])
        samples=[]
        for r in rows:
            a=r['sample']
            key=a['evidence_id']
            image,z=pixels(path,key)
            assert z['call_id']==m['cid'] and z['public']['attempt_id']==m['attempt']==r['attempt']
            assert z['public']['operation']==m['operation'] and z['public']['phase']=='carry'
            assert z['sampled_ns']==r['sampled_ns']<=z['published_ns']==r['published_ns']<=r['host_ns']
            assert start<a['sim_s']==z['public']['sim_s']<=m['returned_s']+1.e-8
            assert m['first_ns']<=r['host_ns']<=m['returned_ns']
            rebuilt=watch.observe(image,key,a['sim_s'],z['T_base_tcp'])
            if depth:supplement(rebuilt,branch,image,z['T_base_tcp'])
            assert exact(a,rebuilt)
            samples.append(dict(**a,process_ms=(r['host_ns']-r['read_ns'])*1e-6,shared=r['shared']))
        row=dict(turn=m['turn'],cid=m['cid'],operation=m['operation'],xy=xy,
                 begin_s=start,status=op['status'],reason=op.get('reason'),stages=op['stages'],
                 samples=samples,locked=op['halted'])
        if history and rows and not op['halted']:
            notice,info=watch.history.summarize(lambda key:read_png(path,sid,key))
            logged=one([z for z in trace if z['event']=='scene_history' and z['cid']==m['cid']])
            assert all(logged[k]==v for k,v in info.items())
            assert logged['attempt']==m['attempt'] and logged['source']==sid
            assert logged['host_ns']>=m['returned_ns']
            row.update(scene_changes=notice,history_info=info,history_ns=logged['elapsed_ns'])
        expected='new_surface_in_landing_area' if area else 'new_surface_at_point'
        alerts=[x for x in rows if x['sample']['status']==expected]
        if alerts:
            event=one(alerts)
            assert event is rows[-1] and not any(s in op['stages'] for s in ('lower','release'))
            closed=one([x for x in trace if x['event']=='suffix_invalidated' and x['component']==m['cid']])
            assert closed['parent']==cmd['parent'] and closed['host_ns']>=m['returned_ns']
            assert not any(x['event']=='program_component' and x['turn']==m['turn'] and
                           x['host_ns']>event['host_ns'] for x in trace)
            if not op['halted']:
                assert op.get('reason')==(AREA_STOP if area else SURFACE_STOP) and op['partial'] and op['status']=='stopped'
                stop=one([x for x in trace if x['event']=='carry_interrupted' and x['cid']==m['cid']])
                assert (stop['evidence_id']==event['sample']['evidence_id'] and
                        stop['state']['sim_s']==leg['finished_time']==m['returned_s'])
                row.update(stopped_s=m['returned_s'],notice_s=event['sample']['sim_s'],
                           read_to_stop_ms=1.e-6*(stop['host_ns']-event['host_ns']))
        else:
            assert op.get('reason') not in (AREA_STOP,SURFACE_STOP)
        results.append(row)
    assert sum(len(v['samples']) for v in results)==sum(r['event']=='landing_sample' for r in trace)
    return results


def audit(path,job,report,trace):
    from .carry_audit import places
    area=report['binding']['fixture'] in AREA_CROSSING
    history=report['binding']['fixture'] in JOURNAL_CROSSING
    tracks=report['binding']['fixture'] in LEVEL
    depth=report['binding']['fixture'] in DEPTH
    checks=observed(path,trace,area=area,history=history,report_tracks=tracks,depth=depth)
    extra={}
    if report['binding']['fixture'] in SERVO:
        from .servo_audit import verify as servo
        extra['servo']=servo(path)
    if report['binding']['fixture'] in RAMP:
        from .jaw_audit import verify as jaws
        extra['jaw_references']=jaws(path)
    if report['binding']['fixture'] in WAIT:
        from .snapshot_wait_audit import verify
        extra['passive']=verify(path,trace)
    else:
        assert not any(r['event'] in ('photo_retired','photo_rechecked') for r in trace)
    if report['binding']['fixture'] in HEIGHT:
        from .height_audit import verify as heights
        extra['readouts']=heights(path,job,trace)
    if history:
        from rua_r08m.foundation.signals import recall
        if report['binding']['fixture'] in SPAN:
            from .span_audit import verify
            verify(path,job,trace,checks)
        for v in checks:
            cmd=one([r for r in trace if r['event']=='program_component' and r['cid']==v['cid']])
            receipt=one([json.loads(m['content']) for m in read(path/'history.json')
                         if m.get('tool_call_id')==cmd['parent']])
            src=one([c['result'] for c in receipt['components'] if c['id']==v['cid']])
            assert exact(src.get('scene_changes'),v.get('scene_changes'))
            if not v.get('scene_changes'):continue
            for row in v['scene_changes']['changes']:
                witnesses=[row]
                if row.get('first_sample'):
                    from .landing_archive import confirm_pair
                    assert tracks
                    confirm_pair(v['samples'],row)
                    witnesses.append(row['first_sample'])
                for w in witnesses:
                    sample=recall(path,w['evidence_id'],'d415')
                    assert sample['sim_s']==w['at_s'] and sample['attempt_id']==src['attempt_id']
                    assert not sample['executed'] and not sample['action_snapshot']
            later=[x['turn'] for x in trace if x['event']=='stream_send' and x['turn']>v['turn']]
            for turn in later:
                msg=read(job/'requests'/f'{turn}.wire')['messages']
                item=one([json.loads(m['content']) for m in msg if m.get('tool_call_id')==cmd['parent']])
                presented=([x['result'] for x in item['components'] if x['id']==v['cid']]
                           if 'components' in item else item['calls'])
                assert any(exact(y.get('scene_changes'),v['scene_changes']) for y in presented)
            v['history_on_wire']=later
    assert not any(x['event'] in ('carry_input','operator_delivered') for x in trace)
    # Only after recomputation may we inspect the external fixture.
    file=path/'crossing.jsonl'
    force=list(map(json.loads,file.read_text().splitlines())) if file.exists() else []
    if checks:
        onset=round(checks[0]['begin_s']*1000)
        ticks=CROSSING[report['binding']['fixture']]
        assert [v['t_ms'] for v in force]==list(range(onset,onset+min(ticks,len(force))))
        if not checks[0]['locked']:assert len(force)==ticks
        assert all(v['run']==path.name and v['body']==1 and v['base_N_Nm']==[1.,0,0,0,0,0] for v in force)
    else:
        assert not force
    for v in checks:
        if not v.get('stopped_s'):continue
        alert=v['samples'][-1]
        prior=one([r for r in trace if r['event']=='program_component' and r['cid']==v['cid']])
        next_turn=next((x['turn'] for x in trace if x['event']=='stream_send' and x['turn']>v['turn']),None)
        if next_turn is not None:
            msg=read(job/'requests'/f'{next_turn}.wire')['messages']
            parent=one([m for m in msg if m.get('tool_call_id')==prior['parent']])
            snap=one([x['result'] for x in json.loads(parent['content'])['components'] if x['id']==v['cid']])
            visible=snap['landing_observation']
            assert snap['partial'] and not snap['halted'] and snap['reason']==v['reason']
            assert visible['historical'] and visible['camera']=='d415'
            if alert.get('partial_depth'):
                from .landing_depth import observation
                assert depth and exact(visible,observation(alert)) and len(v['samples'])>=2
                assert visible['previous_evidence_id']==v['samples'][-2]['evidence_id']
                assert 'observed_top_m' not in visible and visible['repeated_interior']>0
            else:
                assert all(visible[k]==alert[k] for k in
                       ('anchor','evidence_id','sim_s','base_xy_m','observed_top_m','observed_span_m','edge_mm'))
            if area:
                assert all(visible[k]==alert[k] for k in ('shared_cells','interior_cells','grid_mm'))
            v['delivered']=next_turn
        if report['binding']['fixture'] in OPTIONS:
            from .landing_options import sample,carried
            ops=read(path/'operations.json')
            log=one([r for r in trace if r['event']=='landing_options' and r['cid']==v['cid']])
            receipt=one([json.loads(m['content']) for m in read(path/'history.json')
                         if m.get('tool_call_id')==prior['parent']])
            src=one([c['result'] for c in receipt['components'] if c['id']==v['cid']])
            n=v['operation']-1
            assert log['attempt']==src['attempt_id']==ops[n]['attempt_id']
            assert log['source']==(src.get('feedback_end') or {}).get('evidence_id')
            if not src.get('feedback_end'):assert log['error']=='end_unavailable'
            if log['error'] is None:
                plan=sample(path,v['cid'],src,ops[n],ops[:n],read(path/'stages.json'),associate=carried)
                assert exact(plan,src.get('support_map')) and log['attached']==(plan is not None)
                if next_turn is not None:assert exact(plan,snap.get('support_map'))
            else:
                assert not log['attached'] and 'support_map' not in src
            v.update(options_ms=log['elapsed_ns']*1.e-6,options=src.get('support_map'),options_error=log['error'])
        v['old_point']=places(report,v['xy'])
        nxt=next((r for r in trace if r['event']=='motion_interval' and
                  r['turn']>v['turn'] and r.get('first_ns')),None)
        if nxt:
            resume=one([r for r in trace if r['event']=='carry_resumed' and r['cid']==nxt['cid']])
            assert nxt['first_ns']<=resume['host_ns']<=nxt['returned_ns']
            assert resume['timing']['kind']=='landing_changed'
            v['resumed']=dict(turn=nxt['turn'],tool=nxt['tool'],args=nxt['args'],
                sim_gap_s=nxt['start_s']-v['stopped_s'],timing=resume['timing'])
    return dict(carries=checks,environment_ticks=len(force),**extra,scope='Only positive measured changes can cancel descent. Silence does not establish clearance.')
