"""Offline only. Reconcile closed local OpenArm jobs without a controller or model."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from backend import put
from harness01.context import compact
from r01_v2_count import usage
from rua_r08m.effects import solve, brief
from rua_r08m.foundation.balance import operation_windows, images, read, lines, one
from rua_r08m.foundation.controls import check_sensor
from rua_r08m.foundation.stream_audit import verify
from .desktop import enc
from .fixtures import TRACKING,RETREAT,USER_EVENTS,ROUTED,PACKED,PACKED_FEEDBACK,CARRY_INPUTS,LIVE_CARRY,CROSSING


def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for buf in iter(lambda:stream.read(1048576),b''):
            h.update(buf)
    return h.hexdigest()


def assert_binding(q, rec, wire, response, raw):
    assert rec['input_sha']==sha256(enc(q)).hexdigest()
    assert rec['image_sha']==images(q)
    rid=rec['client_request_id']
    assert response['client_request_id']==rid
    if not rec['submitted']:
        assert rec['terminal']==response['error']=='context_limit' and wire is None and raw is None
        return
    assert rec['status']==200 and rec['terminal']=='received'
    assert rec['sha256']==sha256(wire).hexdigest() and rec['reply_sha']==sha256(raw).hexdigest()
    assert rec['received_ns']<=rec['submit_ns']<=rec['reply_ns']
    body=json.loads(wire)
    assert images(body)==rec['image_sha']
    assert body==dict(compact({k:v for k,v in q.items() if k!='profile'}),max_tokens=body['max_tokens'])
    assert response==dict(json.loads(raw),profile=q['profile'],client_request_id=rid,capacity=32768)
    assert rec['usage']==response['usage']
    assert body['max_tokens']+rec['expected']==32760
    usage(rec['expected'],response,output_limit=body['max_tokens'])
    for m in body['messages']:
        if m['role']=='tool':
            check_sensor(json.loads(m['content']))


def transport(job,path,ev,trace):
    root=job/'requests'
    rows,role,turns,shown=[],{},{},{}
    counts=Counter()
    calls={}
    ids=set()
    inputs=ev['requests']
    bind=read(job/'binding.json')
    assert len(inputs)==len(list(root.glob('*.log')))==len(list(path.glob('*.request.json')))
    for i,r in enumerate(inputs):
        rec=read(root/f'{i}.log')
        rid=rec['client_request_id']
        assert rid not in ids and i==rec['turn']
        ids.add(rid)
        q=read(path/f'{i}.request.json')
        resp=read(path/f'{i}.response.json')
        submitted=rec['submitted']
        sent=(root/f'{i}.wire').read_bytes() if submitted else None
        raw=(root/f'{i}.raw').read_bytes() if submitted else None
        if bind['deployment'].get('provider')=='configured simulation service':
            from .simulation_gpt import audit as external_binding
            external_binding(job,i,q,rec,sent,resp,raw)
        else:
            assert_binding(q,rec,sent,resp,raw)
        who=r.get('source','actor')
        if bind.get('light_visual'):
            assert bind['feedback']=='visual'
            if who=='proposal':
                assert q['reasoning_effort']=='none' and q['tools']==[] and len(rec['image_sha'])==2
            else:
                assert who=='actor' and q['reasoning_effort']=='low'
        role[i]=who if submitted else 'unsubmitted'
        row=dict(turn=i,request_id=rid,role=who,terminal=rec['terminal'],expected=rec['expected'],
                 received_ns=rec['received_ns'],input_sha=rec['input_sha'],s=r['s'])
        rows.append(row)
        if not submitted:
            assert i==len(inputs)-1 and not (root/f'{i}.submit').exists() and r.get('usage') is None
            continue
        assert read(root/f'{i}.submit')=={k:v for k,v in rec.items()
                    if k not in ('reply_ns','status','reply_sha','usage','terminal')}
        assert rec['usage']==r['usage']
        shown[i]=rec['image_sha']
        turns[i]=[dict(event=k,monotonic_ns=t) for k,t in (
            ('post_intent',rec['submit_ns']),('transport_response',rec['reply_ns']))]
        row.update({k:rec[k] for k in ('submit_ns','reply_ns','image_sha','sha256','reply_sha','usage')})
        counts[who+'_requests']+=1
        counts['response_s']+=r['s']
        for k in ('prompt_tokens','completion_tokens','total_tokens'):
            counts[k]+=r['usage'][k]
            counts[who+'_'+k]+=r['usage'][k]
        cached=(r['usage'].get('prompt_tokens_details') or {}).get('cached_tokens')
        if cached is None:
            assert bind['deployment'].get('provider')=='configured simulation service'
            counts['cache_unreported_requests']+=1
        else:
            counts['cached_tokens']+=cached
        message=resp['choices'][0]['message']
        batch=message.get('tool_calls') or []
        row['calls']=[a['function']['name'] for a in batch]
        if who=='actor':
            for a in batch:
                assert a['id'] not in calls
                calls[a['id']]=(i,a['function'])
            if not batch:
                row['answer']=message['content']
    assert counts['actor_requests']+counts['proposal_requests']==len(list(root.glob('*.raw')))
    children={}
    for row in trace:
        if row['event']=='program_component':
            cid=row['cid']
            assert cid not in children and cid not in calls
            parent=one([v for v in ev['calls'] if v['id']==row['parent']])
            assert parent['schema'] and parent['tool']=='workspace'
            i,fn=calls[row['parent']]
            assert fn['name']=='workspace' and i==row['turn']==parent['i']
            piece=one([v for v in parent['result']['components'] if v['id']==cid])
            assert piece['tool']==row['tool']
            check_sensor(piece['result'])
            children[cid]=row
            calls[cid]=(i,dict(name=row['tool'],arguments=json.dumps(row['args'],allow_nan=False)))
    for x in trace:
        if x['event']=='runtime_call' and x['stage']=='committed':
            assert x['origin']==('program' if x['cid'] in children else 'native')
            i,fn=calls[x['cid']]
            if x['host_ns']<rows[i]['reply_ns']:
                assert bind.get('workspace') in ('duplex','coder') and x['cid'] in children
                a=one([v for v in trace if v['event']=='prefix_admitted' and v['cid']==x['cid']])
                assert rows[i]['submit_ns']<=a['received_ns']<=a['host_ns']<=x['host_ns']
            h=sha256(json.dumps(json.loads(fn['arguments']),sort_keys=True,allow_nan=False).encode())
            assert fn['name']==x['tool'] and x['args_sha']==h.hexdigest()
    return rows,role,turns,shown,dict(counts)


def effects_by_goal(path,ev):
    groups=solve(path)
    objects=read(path/'config.json')['objects']
    assert set(groups)=={f'block{i}' for i in range(len(objects))}
    end=next(iter(groups.values()))[-1]['post']
    boundaries=[o['sim_s'] for o in ev.get('research_followups',[])]
    windows=[]
    for label,t,u in zip(['first']+['second']*len(boundaries)+['post_eval'],
                       [0.45]+boundaries+[ev['sim_s']],boundaries+[ev['sim_s'],end],strict=True):
        if u<=t+1e-9:
            continue
        row=dict(period=label,start=t,end=u,objects={})
        for k,g in groups.items():
            w=[a for a in g if t-1e-8<=a['t']<u-1e-8]
            assert len(w)==round(1000*(u-t))
            d=brief(w)
            tail=d.pop('end')
            d['delta_mm']=[1000*(b-a) for a,b in zip(d['xyz_first'],d['xyz_last'])]
            d['end_contact_counts']=[tail[key] for key in ('pad_pairs','table','n_other')]
            d.pop('first_hand_and_table')
            row['objects'][k]=d
        windows.append(row)
    return dict(total_integrations=len(next(iter(groups.values()))),simulated_s=end,
                initial_settle_s=.45,periods=windows,
                interpretation='Pre-step poses, paired contact observations and summed durations. '
                'No future sample or post_eval is available as an actor observation.')


def audit(tag):
    if not __debug__:
        raise RuntimeError('audit requires assertions enabled')
    assert re.fullmatch('R08OF[0-9]+',tag)
    job=Path('runs/r08-jobs')/tag
    assert (job/'exit').read_text().strip()=='0' and (job/'end').exists()
    header=one([x for x in (job/'log').read_text().splitlines() if x.startswith(tag+' ')])
    path=Path('runs')/header.split()[1]
    assert re.fullmatch('[0-9a-f]{32}',path.name)
    bind=read(job/'binding.json')
    assert bind['tag']==tag and bind['config']==read(path/'config.json')
    ev=read(path/'events.json')
    trace=lines(path/'runtime.jsonl')[0]
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished']
    assert all(x['run']==path.name for x in trace)
    rows,roles,turns,shown,cost=transport(job,path,ev,trace)
    windows=operation_windows(path,trace,rows,roles,turns,shown)
    for w in windows:
        if 'side' not in w:
            continue
        a=one([v for v in trace if v['event']=='motion_interval' and v['cid']==w['cid']])
        r=rows[w['side']['turn']]
        w['side']['transport_overlaps_last_sample_ms']=max(0,min(a['last_ns'],r['reply_ns'])-
                                                           max(a['first_ns'],r['submit_ns']))/1e6
    refusals=[]
    observed=[]
    nested=[dict(child,i=c['i']) for c in ev['calls'] if c['tool']=='workspace'
            for child in c['result'].get('components',[])]
    for v in ev['calls']+nested:
        result=v['result']
        err=result.get('error')
        if result.get('status')=='completed' and isinstance(err,dict):
            # The handler calls a tracking residual "error" even on completed poses.
            continue
        if err or result.get('status') in ('stopped','rejected','unknown'):
            refusals.append(dict(turn=v['i'],call=v['id'],tool=v['tool'],
                reason=err or result.get('reason'),status=result.get('status'),
                unknown=result.get('execution_unknown',False)))
    opfile=read(path/'operations.json')
    for op in opfile:
        t0,t1=(op[k]['sim_time'] for k in ('actual_before','actual_after'))
        matches=[w for w in windows if w['attempt']==op['attempt_id']]
        # A failed search can produce a confirmed zero-motion operation.
        if t1>t0:
            assert len(matches)==1
        observed.append(dict(number=op['operation_number'],attempt=op['attempt_id'],
                   sim_s=[t0,t1],status=op['status'],partial=op['partial'],halted=op['halted'],
                   intent=op['intent'],tool=op['tool'],reason=op.get('reason')))
    gpu=[int(x.split(',')[1].split()[0]) for x in (job/'gpu.csv').read_text().splitlines()[1:]]
    cost.update(gpu_used_peak_mib=max(gpu),wall_s=ev['wall_s'],sim_s=ev['sim_s'])
    out=dict(job=tag,run=path.name,code=(job/'code').read_text().strip(),binding=bind,
             history=rows,termination=ev['termination'],exception=ev.get('exception'),
             controller_isolated=trace[-1]['isolated'],cost=cost,operations=windows,
             physical=effects_by_goal(path,ev),refusals=refusals,controller=observed,
             receipt_stages=Counter(x['stage'] for x in trace if x['event']=='runtime_call'),
             followup=ev.get('research_followups',[]))
    if bind.get('workspace'):
        from .arm_cell_audit import audit_program
        out['program']=audit_program(path,job,ev,trace,rows,roles,shown,windows)
    if bind.get('fixture') in USER_EVENTS:
        from .steering_audit import audit as steering_audit
        out['steering']=steering_audit(path,job,out,trace)
    if bind.get('fixture') in TRACKING:
        from .follow_audit import audit as follow_audit
        out['surface']=follow_audit(path,out,trace)
    if bind.get('fixture') in CARRY_INPUTS:
        from .carry_audit import audit as carry_audit
        out['carry_redirect']=carry_audit(path,job,out,trace)
    if bind.get('fixture') in CROSSING:
        from .landing_audit import audit as landing
        out['landing']=landing(path,job,out,trace)
    if bind.get('fixture') in LIVE_CARRY or bind.get('fixture') in CROSSING:
        from .timed_audit import audit as timed_audit,clock_check
        out['loaded_wait']=timed_audit(path,trace)
        observed_clock=clock_check(ev,trace,required=bind['history'] in ('rolling_window','linked_window','table_window'))
        if observed_clock:out['loaded_wait']['observed_clock']=observed_clock
    if bind.get('fixture') in RETREAT:
        from .contact_audit import consequences
        out['withdrawals']=consequences(path)
    if bind.get("fixture") in ROUTED:
        from .entry_audit import audit as route_audit
        out["routes"]=route_audit(path)
    if bind.get("fixture") in PACKED:
        from .packet import audit as packet_audit
        out["packet_stream"]=packet_audit(path)
    if bind.get('fixture') in PACKED_FEEDBACK:
        from .packet import feedback_audit
        out['packet_feedback']=feedback_audit(path)
    frames=verify(out,path)
    return out,frames,path,job


def main(tag):
    out,frames,path,job=audit(tag)
    print(tag,out['termination'],out['cost'])
    for x in out['physical']['periods']:
        for k,v in x['objects'].items():
            print(x['period'],k,*(round(v[p],4) for p in ('peak_rise_mm','net_xy_mm','both_sides_off_support_s')),
                  v['end_contact_counts'])
    if '--write' in sys.argv:
        dest=Path('rua_r08f')/tag[3:]
        dest.mkdir()
        put(dest/'report.json',out)
        import lzma
        (dest/'frames.json.xz').write_bytes(lzma.compress(enc(frames)))
        files=[p for folder in (job,path) for p in folder.rglob('*') if p.is_file()]
        files.append(Path('runs')/(tag+'-launch.log'))
        with (dest/'originals.sha256').open('x') as f:
            for p in sorted(files):
                print(digest(p),str(p),file=f,sep='  ')


if __name__=='__main__':
    main(sys.argv[1])
