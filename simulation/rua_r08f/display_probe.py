"""All independent preview cells after the last SF268 motion. Read-only."""
from pathlib import Path
from hashlib import sha256
import json
from .approach_review import sealed,check,lines,run_dir
from .session_probe import Stateful
from .cell_view import exact


def replay(root,ev,fixed,q,reply,live):
    t=q['turn']
    trial=Stateful([dict(function=dict(name=k)) for k in ('workspace','preview_move')])
    trial.live_statements=live
    trial.output_alias=True
    trial.asset_sources=True
    trial.data_inspection=True
    for e in ev:
        if e['kind']!='cell_state' or e['turn']>=t:continue
        d=e['changes']
        check(sha256(json.dumps(d,allow_nan=False).encode()).hexdigest()==e['digest'],'bad state')
        trial.saved.update(d['saved'])
        for name in d['not_persisted']:trial.cell_variables.pop(name,None)
        trial.cell_variables.update(d['variables'])
    def read(cid,tool,args):
        check(tool=='preview_move' and args==q['args'],'not exact request')
        return reply
    trial.actor=read
    raw=fixed(f'{t}.sse').read_bytes()
    msg=json.loads(fixed(f'{t}.response').read_bytes())
    result,collected,mirror=trial.submit(t,raw.splitlines(keepends=True))
    check(raw==mirror and json.loads(collected)==msg and
          msg['choices'][0]['message']['tool_calls'][0]['id']==q['parent'],'collection')
    one,=result['components']
    out=result['output']
    check(len(trial.select('notebook_rpc'))==1 and one['status']=='read' and
          one['execution'] is None and 'error' not in out and 'state_error' not in out,'cell')
    show=out['display']
    display=show['value']
    check(show['space']=='saved' and exact(display,trial.saved[show['name']]) and
          show['name'] in out['stored']['saved'] and out['result'] is None,'unbound assignment')
    check(exact(display if one.get('result_equals_display') else one.get('result'),reply),'lost child')
    s,=trial.select('cell_state')
    check(any(v==reply['ref'] or exact(v,reply) for v in s['changes']['saved'].values()),'missing ref')
    return dict(display=show['name'],alias=bool(one.get('result_equals_display')),
                stream_sha256=sha256(raw).hexdigest(),state_sha256=s['digest'])


def compare():
    root=run_dir('SF268')
    fixed=sealed(root,Path('rua_r08f/F268'))
    ev=lines(fixed(next(root.glob('?'*32+'.jsonl')).name))
    replies={e['call_id']:e['result'] for e in ev if e['kind']=='receipt'}
    deliveries={e['wire'] for e in ev if e['kind']=='delivery' and e['accepted_response']}
    last=max(e['turn'] for e in ev if e['kind']=='charge')
    start=max(j for j,e in enumerate(ev) if e['kind']=='dispatch')
    qs=[e for e in ev[start:] if e['kind']=='notebook_rpc' and e['tool']=='preview_move']
    rows=[]
    for q in qs:
        t=q['turn']
        reply=replies[q['child']]
        if reply['status']!='read':continue
        check(not reply.get('execution') and reply['ref'] and q['args']==reply['args'],'not a read')
        old=replies[q['parent']]
        check(old['output'].get('result') is None and 'result' not in old['components'][0],'old display')
        if t<last:
            wire=fixed(f'{t+1}.wire').read_bytes()
            check(sha256(wire).hexdigest() in deliveries,'missing delivery')
            item,=[x for x in json.loads(wire)['messages'] if x.get('tool_call_id')==q['parent']]
            shown=json.loads(item['content'])
            check(shown['output']==old['output'] and shown['components']==old['components'],'old evidence')
        a,b=[replay(root,ev,fixed,q,reply,live) for live in (False,True)]
        check(a==b,'mode mismatch')
        rows.append(dict(turn=t,ref=reply['ref'],next_wire=t+1 if t<last else None,
                         original_error=old['output'].get('error'),**a))
    check(len(rows)==len({r['ref'] for r in rows}) and rows,'duplicate/missing ref')
    return dict(source=root.name,charged=last,previews=len(rows),
                original_failed=sum(bool(r['original_error']) for r in rows),
                repaired_receipts=len(rows),rows=rows,
                scope='Only fixed completed preview reads with their own original inputs. '
                      'No execution, additional inference, replay of motion or causal task inference.')


if __name__=='__main__':
    print(json.dumps(compare(),indent=2))
