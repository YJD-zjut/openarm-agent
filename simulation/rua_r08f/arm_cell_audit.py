"""No simulator. Verify actor SSE / parent / child / public receipt / next image."""
from hashlib import sha256
import json
from rua_r08m.foundation.balance import read,one
from .raw_stream import reconstruct


def audit_program(path,job,ev,trace,rows,roles,shown,windows):
    def query(event,**kw):
        return [v for v in trace if v['event']==event and all(v.get(k)==x for k,x in kw.items())]

    turns=[i for i in roles if roles[i]=='actor']
    assert set(turns)=={int(p.stem) for p in path.glob('*.sse')}
    assert len(turns)==len(query('stream_send'))==len(query('stream_end'))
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
                assert not kids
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
                assert (one(gate)['host_ns']<=kid['host_ns']<=begin['host_ns']
                        <=end['host_ns']<=marks[-1]['host_ns']<=one(ret)['host_ns'])
                result=component['result']
                assert end['execution']==result.get('attempt_id')
                if kid['tool']=='get_robot_snapshot' and result.get('snapshot_id'):
                    expected.extend(sha256((path/(result['snapshot_id']+name+'.png')).read_bytes()).hexdigest()
                                    for name in ('d415','d435'))
                row['children'].append(dict(tool=kid['tool'],id=cid,images=component['images'],
                    attempt=end['execution'],receipt=end['receipt'],
                    tracked_motion=any(w['cid']==cid for w in windows)))
            if next_turn is not None:
                assert all(h in shown[next_turn] for h in expected)
                wire=read(path/f'{next_turn}.request.json')
                tool=one([m for m in wire['messages'] if m.get('tool_call_id')==parent])
                view=json.loads(tool['content'])
                if view!=receipt:
                    from .cell_view import eligible,display,exact
                    assert read(job/'binding.json')['workspace']=='indexed' and eligible(receipt)
                    assert exact(view,display(parent,receipt,mode='index'))
                    row['condensed_next']=True
                row['next_actor']=next_turn
    assert seen=={v['cid'] for v in query('runtime_call',stage='committed',origin='program')}
    return dict(streams=sealed,cells=cells,scope='SSE unique response and controller binding. '
                'A positive lead is early evaluation or a suspended call, never early physical dispatch.')
