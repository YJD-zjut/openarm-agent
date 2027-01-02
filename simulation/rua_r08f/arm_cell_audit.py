"""No simulator. Verify actor SSE / parent / child / public receipt / next image."""
from hashlib import sha256
import json
import math
from rua_r08m.foundation.balance import read,one
from .raw_stream import reconstruct,emitted


def motion_evidence(path,begin,end,seal,x):
    """Encoder displacement from the pre-dispatch FK. No policy thresholds."""
    samples=read(path/f"{begin['cid']}.encoders.json")
    base=samples[0]
    assert base[0]<=begin['host_ns']<=end['host_ns'] and base[1]==x['start_s']
    assert samples[-1][0]<=end['host_ns'] and samples[-1][1]<=x['returned_s']
    assert all(a[0]<b[0] and a[1]<b[1] for a,b in zip(samples,samples[1:]))
    if len(samples)>1:
        assert begin['host_ns']<=samples[1][0]<=x['first_ns']
    def mm(p):
        return 1000*math.dist(p[2:5],base[2:5])
    out=dict(samples=len(samples)-1)
    for tag in ('last_payload','completed'):
        t=seal[tag+'_ns']
        past=[v for v in samples[1:] if v[0]<=t]
        first=next((v[0] for v in samples[1:] if mm(v)>=1),None)
        out[tag]=dict(samples=len(past),max_tcp_mm=max((mm(v) for v in past),default=0),
                      max_slider_delta_mm=max((1000*abs(v[5]-base[5]) for v in past),default=0),
                      first_mm_lead_ms=None if first is None else (t-first)/1e6,
                      first_step_lead_ms=(t-x['first_ns'])/1e6 if 'first_ns' in x else None)
    return out


def verify_views(hist,messages,run,tasks,changes,*,measured=False,rolling=False,linked=False,row_errors=False,pressure=None):
    """Recreate every projected tool message, without accepting arbitrary summaries.

    Image retention and notebook text are handled separately. Neither can
    change a tool entry, the source code or the user instruction.
    """
    from .task_window_probe import session
    from .journal import project as journal
    from .cell_view import project as cells
    from .task_window import project as task_view
    from .clearance_view import project as probe_view
    source=hist[:len(messages)]
    s=session(source)
    base=cells(journal(source,s.receipts),s.receipts,mode='receipts')
    projected,ids=task_view(source,base,s.receipts,s.issued)
    assert ids==tasks
    bound=[]
    out,ids=probe_view(source,projected,s.receipts,s.issued,run=run,measured=measured,rolling=rolling,
                       linked=linked,row_errors=row_errors,verified=bound)
    assert ids==changes
    if pressure:
        from .probe_table import compress
        from .probe_table_study import check
        from .vision_window import VisionWindow
        assert pressure['limit']==VisionWindow().manager.max_prompt_tokens
        if pressure['parents']:
            assert pressure['before']>pressure['limit'] and 0<pressure['after']<pressure['before']
            revised,keys=compress(run,bound,out)
            assert keys==pressure['parents'] and check(s,out,revised,keys)
            out=revised
        else:
            assert pressure['before']==pressure['after']
    verified=[]
    for prior,a,b in zip(source,out,messages,strict=True):
        assert prior['role']==a['role']==b['role']
        if a['role'] in ('tool','assistant') or a['role']=='user' and isinstance(prior['content'],str):
            assert a==b
        if a['role']=='tool':
            verified.append(a['tool_call_id'])
    return verified


def audit_program(path,job,ev,trace,rows,roles,shown,windows):
    def query(event,**kw):
        return [v for v in trace if v['event']==event and all(v.get(k)==x for k,x in kw.items())]

    binding=read(job/'binding.json')
    mode=binding['workspace']
    live=mode in ('duplex','coder')
    exposed=set()
    turns=[i for i in roles if roles[i]=='actor']
    assert set(turns)=={int(p.stem) for p in path.glob('*.sse')}
    assert len(turns)==len(query('stream_send'))==len(query('stream_end'))
    projected={}
    if binding.get('geometry') in ('inspection','observed'):
        run=path.name if binding['history'] in ('event_window','measured_window','rolling_window','linked_window','table_window') else None
        hist=read(path/'history.json')
        originals={v['id']:v['result'] for v in ev['calls']}
        from .cell_view import exact
        for m in hist:
            if m['role']=='tool':
                assert exact(originals[m['tool_call_id']],json.loads(m['content']))
        for i in turns:
            updates=query('clearance_view',turn=i)
            if not updates:continue
            projected[i]=verify_views(hist,read(path/f'{i}.request.json')['messages'],run,
                                      one(query('task_window',turn=i))['parents'],one(updates)['parents'],
                                      measured=binding['history'] in ('measured_window','rolling_window','linked_window','table_window'),
                                      rolling=binding['history'] in ('rolling_window','linked_window','table_window'),
                                      linked=binding['history'] in ('linked_window','table_window'),
                                      pressure=one(query('table_window',turn=i)) if binding['history']=='table_window' else None,
                                      row_errors=one(updates).get('row_errors',False))
    seen=set()
    sealed=[]
    cells=[]
    for i in turns:
        post=one(query('stream_send',turn=i))
        seal=one(query('stream_end',turn=i))
        assert read(job/'requests'/f'{i}.wire')['stream'] is True
        resp=reconstruct(path/f'{i}.sse',job/'requests'/f'{i}.raw',seal)
        assert resp['id']==seal['response_id']
        assert (rows[i]['submit_ns']<=post['send_ns']<=seal['first_token_ns']<=seal['completed_ns']
                <=seal['collected_ns']<=rows[i]['reply_ns'])
        sealed.append(dict(turn=i,frames=seal['frames'],ttft_ms=(seal['first_token_ns']-post['send_ns'])/1e6,
                           collect_ms=(seal['collected_ns']-seal['completed_ns'])/1e6))
        if live:
            assert seal['last_payload_ns']<=seal['finish_ns']<=seal['completed_ns']
            sealed[-1].update(wire_ms=(seal['completed_ns']-post['send_ns'])/1e6,
                              actor_after_wire_ms=(rows[i]['reply_ns']-seal['completed_ns'])/1e6)
        for cmd in resp['choices'][0]['message'].get('tool_calls') or []:
            if cmd['function']['name']!='workspace':
                continue
            parent=cmd['id']
            marks=query('stream_cell',cid=parent)
            gate=[v for v in marks if v['phase']=='admitted']
            prefixes=[v for v in marks if v['phase']=='statement' and v['prefix']]
            kids=query('program_component',parent=parent)
            ret=query('program_return',parent=parent)
            if gate:
                assert rows[i]['reply_ns']<=one(gate)['host_ns']<=marks[-1]['host_ns']
                assert marks[-1]['phase']=='closed'
            else:
                assert not kids or live and len(query('prefix_admitted',parent=parent))==len(kids)
            row=dict(turn=i,call_id=parent,admitted=bool(gate),statements=len(prefixes),
                     lead_ms=[(seal['completed_ns']-v['host_ns'])/1e6 for v in prefixes],
                     children=[],returned=bool(ret))
            cells.append(row)
            if not ret:
                assert not kids
                continue
            receipt=one([x for x in ev['calls'] if x['id']==parent])['result']
            assert one(ret)['children']==[x['cid'] for x in kids]
            assert one(ret)['status']==receipt['status']
            row['status']=receipt['status']
            if 'error' in receipt['output']:
                row['error']=str(receipt['output']['error'])[:160]
            next_turn=next((t for t in turns if t>i),None)
            expected=[]
            for kid,component in zip(kids,receipt['components'],strict=True):
                cid=kid['cid']
                assert cid==component['id'] and cid not in seen
                seen.add(cid)
                begin,end=query('runtime_call',cid=cid)
                assert begin['stage']=='committed' and end['stage']=='returned'
                assert kid['host_ns']<=begin['host_ns']<=end['host_ns']<=marks[-1]['host_ns']<=one(ret)['host_ns']
                early=query('prefix_admitted',parent=parent,cid=cid)
                info={}
                if early:
                    a=one(early)
                    exposed.add(cid)
                    assert live and a['response_id']==seal['response_id'] and a['turn']==i
                    assert post['send_ns']<=a['received_ns']<=a['host_ns']<=kid['host_ns']
                    raw,parts=emitted(path/f'{i}.sse',a['frame'],parent)
                    assert sha256(raw.encode()).hexdigest()==a['wire_sha']
                    assert sha256(parts[a['statement']].encode()).hexdigest()==a['statement_sha']
                    assert cmd['function']['arguments'].startswith(raw)
                    assert json.loads(cmd['function']['arguments'])['code'].startswith(''.join(parts))
                    mark=one([v for v in prefixes if v['idx']==a['statement']])
                    assert mark['digest']==a['statement_sha'] and mark['host_ns']<=a['host_ns']
                    final=one(query('prefix_sealed',parent=parent))
                    assert cid in final['children']
                    ack=one([v for v in query('prefix_receipt',parent=parent) if v['component']['id']==cid])
                    assert ack['component']==component
                    assert end['host_ns']<=ack['host_ns']<=final['host_ns']<=rows[i]['reply_ns']
                    info=dict(frame=a['frame'],statement=a['statement'],
                        commit_lead_ms=(seal['completed_ns']-begin['host_ns'])/1e6,
                        commit_to_last_payload_ms=(seal['last_payload_ns']-begin['host_ns'])/1e6,
                        return_lead_ms=(seal['completed_ns']-end['host_ns'])/1e6)
                    motion=query('motion_interval',cid=cid)
                    if motion:
                        info['encoder']=motion_evidence(path,begin,end,seal,one(motion))
                else:
                    assert one(gate)['host_ns']<=kid['host_ns']
                result=component['result']
                assert end['execution']==result.get('attempt_id')
                if kid['tool']=='get_robot_snapshot' and result.get('snapshot_id'):
                    expected.extend(sha256((path/(result['snapshot_id']+name+'.png')).read_bytes()).hexdigest()
                                    for name in ('d415','d435'))
                row['children'].append(dict(tool=kid['tool'],id=cid,images=component['images'],
                    attempt=end['execution'],receipt=end['receipt'],
                    tracked_motion=any(w['cid']==cid for w in windows),**info))
            if next_turn is not None:
                assert all(h in shown[next_turn] for h in expected)
                wire=read(path/f'{next_turn}.request.json')
                tool=one([m for m in wire['messages'] if m.get('tool_call_id')==parent])
                view=json.loads(tool['content'])
                if view!=receipt:
                    from .cell_view import eligible,display,exact
                    assert mode in ('indexed','duplex','coder','coder-sealed') and eligible(receipt)
                    if next_turn in projected:
                        assert parent in projected[next_turn]
                        row['all_tool_views_verified']=len(projected[next_turn])
                    else:
                        fmt='receipts' if binding['history'] in ('receipts','vision_window','task_window',
                                                                 'current_window','event_window','measured_window','rolling_window','linked_window','table_window') else 'index'
                        assert exact(view,display(parent,receipt,mode=fmt))
                    row['condensed_next']=True
                row['next_actor']=next_turn
    assert seen=={v['cid'] for v in query('runtime_call',stage='committed',origin='program')}
    assert exposed=={x['cid'] for x in query('prefix_admitted')}
    if live:
        return dict(streams=sealed,cells=cells,scope='Arrival of last payload and DONE on the host. '
                    'An early RPC is not motion. Encoder displacement includes dynamics and sensor drift.')
    return dict(streams=sealed,cells=cells,scope='SSE unique response and controller binding. '
                'A positive lead is early evaluation or a suspended call, never early physical dispatch.')
