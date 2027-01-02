"""SF254 original byte transport and actual read-only children. No body or model."""
from pathlib import Path
from hashlib import sha256
import json
from .approach_review import sealed,check,lines,run_dir
from .panda_probe import Fixture


class Stateful(Fixture):
    retain_cells=True


def run():
    root=run_dir('SF254')
    fixed=sealed(root,Path('rua_r08f/F254'))
    ev=lines(fixed(next(root.glob('?'*32+'.jsonl')).name))
    replies={e['call_id']:e['result'] for e in ev if e['kind']=='receipt'}
    reads=[e for e in ev if e['kind']=='notebook_rpc' and e['turn'] in (1,2)]
    check([r['tool'] for r in reads]==['surface_point','surface_point','hand_geometry']
          and all(replies[r['child']]['status']=='read' for r in reads),'unexpected method or status')
    tools=[dict(function=dict(name=k)) for k in ('workspace','surface_point','hand_geometry')]
    out=[]
    for impl,live in ((Fixture,False),(Stateful,False),(Stateful,True)):
        pending=reads.copy()
        def actor(cid,tool,args):
            original=pending.pop(0)
            check(original['tool']==tool and args==original['args'],'unmatched input')
            return replies[original['child']]
        trial=impl(tools)
        trial.actor=actor
        trial.live_statements=live
        trial.asset_sources=True
        turns=[]
        for t in (1,2):
            raw=fixed(f'{t}.sse').read_bytes()
            message=json.loads(fixed(f'{t}.response').read_bytes())
            result,actual,mirror=trial.submit(t,raw.splitlines(keepends=True))
            check(raw==mirror and message==json.loads(actual),'collection')
            cid=message['choices'][0]['message']['tool_calls'][0]['id']
            item=result['output']
            if not trial.retain_cells:
                check(item==replies[cid]['output'],'legacy output')
            else:
                check(item['result']==replies[reads[0 if t==1 else 2]['child']] and
                      trial.saved['blue_surface']==replies[reads[1]['child']],'wrong history or return')
                if t==2:
                    check(trial.cell_variables['b']==trial.saved['blue_surface'] and
                          trial.asset_writers['blue_surface'][1]['call_id']==turns[0]['cid'],'writer')
            turns.append(dict(turn=t,cid=cid,stream=sha256(raw).hexdigest(),
                    error=item.get('error'),keys=list(trial.saved),
                    globals=list(getattr(trial,'cell_variables',{}))))
        check(not pending and len(trial.select('notebook_rpc'))==3,'missing reads')
        out.append(dict(retain=trial.retain_cells,live_enabled=live,turns=turns,
            commits=[r['digest'] for r in trial.select('cell_state')]))
    check(out[0]['turns'][1]['error']=="KeyError: 'blue_surface'" and
          len(out[1]['commits'])==2 and out[1]['commits']==out[2]['commits'],'contrast')
    return dict(source=root.name,variants=out,read_evidence=[r['child'] for r in reads],
                scope='Original completed streams and original recorded sensor reads only. No timing claim.')


if __name__=='__main__':print(json.dumps(run(),allow_nan=False,indent=2))
