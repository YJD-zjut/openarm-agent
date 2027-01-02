"""Reconstruct the affected SF266 read cells, with no simulator or model."""
from hashlib import sha256
import json
from pathlib import Path
from .approach_review import check,lines,sealed,run_dir
from .session_probe import Stateful


def run():
    root=run_dir('SF266')
    fixed=sealed(root,Path('rua_r08f/F266'))
    ev=lines(fixed(next(root.glob('?'*32+'.jsonl')).name))
    replies={e['call_id']:e['result'] for e in ev if e['kind']=='receipt'}
    writes={e['turn']:e for e in ev if e['kind']=='cell_state'}
    accepted={e['wire'] for e in ev if e['kind']=='delivery' and e['accepted_response']}
    turns=range(18,32)
    requests=[x for x in ev if x['kind']=='notebook_rpc' and x['turn'] in turns]
    children={x['turn']:x for x in requests}
    allowed=('observe','surface_point','preview_move')
    check(len(requests)==len(children) and
          all(m['tool'] in allowed and replies[m['child']]['status']=='read'
              and not replies[m['child']].get('execution') for m in requests),'not an independent read')
    tools=[dict(function=dict(name=k)) for k in ('workspace',*allowed)]
    results=[]
    for live in (False,True):
        trial=Stateful(tools)
        trial.live_statements=live
        trial.output_alias=True
        trial.asset_sources=True
        # Seed only the data that actually committed before the second goal.
        for i,event in writes.items():
            if i>=turns.start:continue
            d=event['changes']
            check(sha256(json.dumps(d,allow_nan=False).encode()).hexdigest()==event['digest'],'state')
            trial.saved.update(d['saved'])
            for k in d['not_persisted']:trial.cell_variables.pop(k,None)
            trial.cell_variables.update(d['variables'])
        pending=requests.copy()
        def read(cid,tool,args):
            q=pending.pop(0)
            check(q['turn']==t and q['tool']==tool and q['args']==args,'unbound read')
            return replies[q['child']]
        trial.actor=read
        items=[]
        previous=trial.cell_variables['out']
        for t in turns:
            packet=fixed(f'{t}.sse').read_bytes()
            message=json.loads(fixed(f'{t}.response').read_bytes())
            result,raw,mirror=trial.submit(t,packet.splitlines(keepends=True))
            check(packet==mirror and json.loads(raw)==message,'collection')
            call,=message['choices'][0]['message']['tool_calls']
            parent=call['id']
            check(writes[t]['parent']==parent,'parent')
            old=replies[parent]['output']['result']
            wire=fixed(f'{t+1}.wire').read_bytes()
            check(sha256(wire).hexdigest() in accepted,'delivery')
            shown,=[m for m in json.loads(wire)['messages'] if m.get('tool_call_id')==parent]
            check(json.loads(shown['content'])['output']['result']==old,'projected return')
            new=result['output']['result']
            key=json.loads(call['function']['arguments'])['key']
            if t in children:
                q=children[t]
                check(old==previous and old!=new and new==replies[q['child']],'stale alias or bad new return')
                check(trial.saved[key]==new,'wrong commit')
            else:
                check(new==old and 'out' in writes[t]['changes']['variables'],'explicit output changed')
                previous=old
            items.append(dict(turn=t,original_written_key=key,method=children[t]['tool'] if t in children else None,
                         stale_delivered=old!=new,original_sse=sha256(packet).hexdigest()))
        check(not pending and len(trial.select('notebook_rpc'))==len(requests),'reads')
        results.append(dict(live=live,rows=items,state_digests=[e['digest'] for e in trial.select('cell_state')]))
    check(results[0]['rows']==results[1]['rows'] and
          results[0]['state_digests']==results[1]['state_digests'],'mode difference')
    return dict(source=root.name,turns=len(turns),reads=len(requests),results=results,
                scope='Only verified recorded read replies. Actual SSE, fixed decisions. No saved code or physical replay.')


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
