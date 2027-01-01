"""Offline, after actor and independent worker archiving. Never imported into policy.

Compare clocks *only* within a host. Observed phases from the laptop journal
are upper bounds for the corresponding remote progress. There is no midpoint
estimate of network latency and no comparison between unrelated monotonic epochs.
"""
import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import os
import sys

import numpy as np
from backend import put
from rua_r08m.receipts import read,lines,one,audit
from rua_r05m.session_binding import fingerprint
from rua_r08m.effects import effects


def images(q):
    return [sha256(base64.b64decode(v['image_url']['url'].split(',')[1],validate=True)).hexdigest()
            for m in q['messages'] if isinstance(m['content'],list)
            for v in m['content'] if v.get('type')=='image_url']


def diff_ms(a,b):
    return None if a is None else round(1e-6*(a-b),3)


def episode(jobs,n,path):
    client=jobs/f'M05-R08E{n}'
    post=jobs/f'M05-R08POST{n}'
    assert (client/'exit').read_text().split()[-1]=='0'
    post_status=(post/'exit').read_text().split()[-1]
    original={name[2:]:digest for digest,name in (
        row.split('  ',1) for row in (post/'original.sha256').read_text().splitlines())}
    assert {str(f.relative_to(path)):sha256(f.read_bytes()).hexdigest() for f in path.rglob('*')
            if f.is_file()}==original
    if post_status=='0':
        bill=audit(client,post,path,refusals=True)
        assert bill==read(post/'verified.json')
    else:
        # No fabricated worker reply for an operator-cancelled turn.
        from .cancel_audit import cancelled
        assert post_status=='1'
        cancelled(path,client,post)
        proof=read(Path(os.environ['R04_OUTPUT'])/'reconciliation.json')
        assert proof==read(jobs/f'M05-R08REC{n}/reconciliation.json')
        assert not list((post/'sam-server/service').glob('*.wire.json'))
        bill=dict(summary=dict(proof['summary'],sam_calls=0),rows=[
            dict(request_id=r['rid'],usage=r['usage']) for r in proof['rows']])
    trace=lines(path/'runtime.jsonl')[0]
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished']
    assert all(o['run']==path.name for o in trace)
    ev=read(path/'events.json')
    rows=bill['rows']
    assert len(rows)==len(ev['requests'])
    tokens=Counter()
    history=[]
    shown={}
    turns={}
    by_role={}
    for i,(row,req) in enumerate(zip(rows,ev['requests'])):
        rid=row['request_id']
        q=read(path/f'{i}.request.json')
        r=read(path/f'{i}.response.json')
        log=lines(client/'requests'/(rid+'.jsonl'))[0]
        assert log[0]['payload_fingerprint']==fingerprint(dict(q,client_request_id=rid))
        if row['usage'] is None:
            assert i==len(rows)-1 and r['client_request_id']==rid and r['delivery']=='unknown'
            assert req['usage'] is None and log[-1]['event']=='unresolved'
            history.append(dict(turn=i,rid=rid,role='unknown_delivery',s=req['s'],usage=None))
            by_role[i]='unknown_delivery'
            continue
        assert log[-1]['response_fingerprint']==fingerprint({k:v for k,v in r.items() if k!='delivery'})
        assert r['client_request_id']==rid and r['usage']==req['usage']==row['usage']
        role=req.get('source','actor')
        by_role[i]=role
        turns[i]=log
        times=images(q)
        shown[i]=times
        for key,val in req['usage'].items():
            tokens[role+'.'+key]+=val
        tokens[role+'.response_s']+=req['s']
        msg=(r.get('choices') or [dict(message={})])[0]['message']
        calls=msg.get('tool_calls') or []
        history.append(dict(turn=i,rid=rid,role=role,image_png_sha256=times,
                            usage=req['usage'],s=req['s'],error=r.get('error'),
                            calls=[x['function']['name'] for x in calls],
                            wire_sha256=log[0]['payload_fingerprint'],
                            reply_sha256=log[-1]['response_fingerprint']))
    summary=operation_windows(path,trace,rows,by_role,turns,shown)
    effect=effects(path)
    for name,v in effect['objects'].items():
        v.pop('first_hand_and_table',None)
    evidence=dict(job=client.name,source=read(client/'request')['source'],run=path.name,
        parameters=read(path/'fixture_config.json') if (path/'fixture_config.json').exists() else None,
        wall_s=ev['wall_s'],sim_s=ev['sim_s'],termination=ev['termination'],cost=bill['summary'],
        by_role=dict(tokens),history=history,operations=summary,
        ordinary_rejections=[dict(turn=r['i'],tool=r['tool'],reason=r['result'].get('error'),
                    status=r['result'].get('status')) for r in ev['calls'] if r['result'].get('error')],
        integration_count=effect['all_solve_steps'],objects=effect['objects'],
        controller_isolated=trace[-1]['isolated'],actor_access='Earlier and returned images are observable. '
        'Receipt, visual recognition, attribution to one channel and actual action effects are distinct.',
        timing='Laptop monotonic journal only. A negative observed offset bounds worker progress '
               'before the last observed control sample. A positive offset alone is not proof of lateness on the GPU. '
               'Use local delivery for availability to actor. Tool and request time can overlap.')
    return evidence


def operation_windows(path,trace,rows,by_role,turns,shown):
    """Bind motion to the original images, receipts and following actor, on either host."""
    summary=[]
    ops=read(path/'operations.json')
    by_attempt={o['attempt_id']:o for o in ops}
    assert len(ops)==len(by_attempt)
    commits=[r['cid'] for r in trace if r.get('stage')=='committed']
    assert len(commits)==len(set(commits))
    assert not set(commits)&{r['cid'] for r in trace if r.get('stage')=='withdrawn'}
    def exposures(r,cameras=('d415','d435')):
        meta=r['public']
        folder=path/'feedback'/meta['evidence_id']
        x=read(folder/'source.json')
        assert all(x[k]==r[k] for k in x)
        for camera,v in x['views'].items():
            for suffix,key in (('png','png_sha256'),('npz','packet_sha256')):
                assert sha256((folder/f'{camera}.{suffix}').read_bytes()).hexdigest()==v[key]
        return [x['views'][k]['png_sha256'] for k in cameras]
    begin=None
    for w in trace:
        if w['event']!='motion_interval' or not w.get('attempt'):
            continue
        cid=w['cid']
        op=by_attempt[w['attempt']]
        assert op['operation_number']==w['operation']
        bind=[v for v in trace if v.get('cid')==cid and v['event']=='runtime_call']
        assert [r['stage'] for r in bind]==['committed','returned']
        assert bind[-1]['execution']==op['attempt_id']
        before=op['actual_before']
        after=op['actual_after']
        pos=lambda s: np.array(s['tcp_pose']['T_base_tcp'])[:3,3]
        if begin is None:
            begin=pos(before)
        a,b=w['first_ns'],w['last_ns']
        early=[x for x in trace if x.get('call_id')==cid and x['event']=='early_exposure']
        end=[x for x in trace if x.get('call_id')==cid and x['event']=='end_exposure']
        window=dict(turn=w['turn'],cid=cid,attempt=op['attempt_id'],status=op['status'],
                    partial=op['partial'],tool=op['tool'],halted=op['halted'],
                    sim_s=[w['start_s'],w['returned_s']],sample_span_ms=diff_ms(b,a),
                    args=w['args'],actual_delta_base_mm=((pos(after)-pos(before))*1000).tolist(),
                    from_start_mm=((pos(after)-begin)*1000).tolist())
        summary.append(window)
        hashes=[]
        for kind,group in [('during',early),('after',end)]:
            if not group:
                continue
            x=one(group)
            assert x['public']['attempt_id']==op['attempt_id']
            pair=exposures(x)
            hashes+=pair
            window[kind]=dict(source=x['public']['evidence_id'],sim_s=x['public']['sim_s'],
                capture_to_ready_ms=diff_ms(x['published_ns'],x['sampled_ns']),
                ready_vs_last_sample_ms=diff_ms(x['published_ns'],b),hashes=pair)
            if kind=='during':
                assert a<=x['sampled_ns']<=x['published_ns']<=b
            else:
                assert x['sampled_ns']>=w['returned_ns']
        following=next((i for i in range(w['turn']+1,len(rows)) if by_role[i]=='actor'),None)
        if following is not None and hashes:
            wire=read(path/f'{following}.request.json')
            assert all(h in shown[following] for h in hashes)
            assert all(window[k]['source'] in str(wire['messages']) for k in ('during','after') if k in window)
            window['next_actor']=following
            window['next_actor_intent_vs_last_ms']=diff_ms(turns[following][0]['monotonic_ns'],b)
        drafts=[x for x in trace if x['event']=='draft_reply' and x['cid']==cid]
        if not drafts:
            continue
        reply=one(drafts)
        i=reply['turn']
        assert by_role[i]=='proposal' and rows[i]['request_id']==reply['rid']
        events=[x for x in trace if x['event']=='surface_read' and x['cid']==cid]
        if events:
            from rua_r08f.spot import nominate
            event=one(events)
            candidates=[x for x in trace if x.get('call_id')==cid and
                        x['event'] in ('early_exposure','stream_exposure') and
                        nominate(x['public'].get('reprojected'))]
            frame=candidates[0]
            pub=frame['public']
            anchor=pub['reprojected']['snapshot']
            assert pub['evidence_id']==event['source'] and anchor==event['snapshot']
            assert pub['attempt_id']==op['attempt_id'] and pub==w['proposal_source']
            assert event['patches']==nominate(pub['reprojected'])
            assert a<=frame['sampled_ns']<=frame['published_ns']<=b
            assert frame['published_ns']<=event['host_ns']<=reply['submit_ns']
            assert len(anchor)==32 and all(c in '0123456789abcdef' for c in anchor)
            old=sha256((path/(anchor+'d415.png')).read_bytes()).hexdigest()
            assert any(old in shown[k] and by_role[k]=='actor' for k in range(w['turn']+1))
            assert shown[i]==[old,*exposures(frame,('d415',))]
        else:
            assert 'proposal_source' not in w and shown[i]==window['during']['hashes']
        log=turns[i]
        local={}
        for e in log:
            phase=e.get('worker_event',{}).get('phase',e['event'])
            local.setdefault(phase,e['monotonic_ns'])
        observed={k:diff_ms(local.get(k),b) for k in (
            'post_intent','accepted','prefill_started','first_token','decode','transport_response')}
        window['side']=dict(turn=i,observed_vs_last_ms=observed,reply_vs_last_ms=diff_ms(reply['reply_ns'],b),
            submitted_in_motion=a<=reply['submit_ns']<b,
            overlap_ms=diff_ms(max(reply['submit_ns'],min(b,reply['reply_ns'])),reply['submit_ns']),
            wait_after_return_ms=max(0.,diff_ms(reply['reply_ns'],w['returned_ns'])),
            before_return=reply['before_return'],before_last_step=reply['before_last_step'])
        if events:
            window['side']['sample']=dict(source=pub['evidence_id'],sim_s=pub['sim_s'],
                hashes=shown[i],snapshot=anchor,patches=event['patches'])
    return summary


if __name__=='__main__':
    jobs=Path(sys.argv[1])
    for n,source in zip(sys.argv[2::2],sys.argv[3::2],strict=True):
        v=episode(jobs,n,Path(source))
        put(Path(os.environ['R04_OUTPUT'])/f'E{n}.json',v)
        print(n,v['termination'],v['by_role'],[x['from_start_mm'] for x in v['operations']])
