"""Post-exit only. Account for a researcher-interrupted final inference separately."""
from pathlib import Path
import sys,json,hashlib,collections
from rua_r06.reconcile import lines
from rua_r05.exchanges import panda
def audit(p):
    e=lines(next(p.glob('?'*32+'.jsonl')))
    assert e[-1]['kind']=='end' and not e[-1]['unknown'] and not e[-1]['locked']
    linked=panda(e,lines(p/'control/audit.jsonl'))
    stats=[]; tools=[]; pending=None; total=0
    for x in e:
        k=x['kind']
        if k in ('current_user_task','research_followup'):
            stats.append(collections.Counter());tools.append(collections.Counter())
        if k=='preflight':
            assert pending is None and x['spent']==total
            t=x['turn']; w=(p/f'{t}.wire').read_bytes()
            assert x['wire']==hashlib.sha256(w).hexdigest()
            pending=x; accepted=False
        if k=='delivery':
            assert x['accepted_response'] and x['wire']==pending['wire'] and not accepted
            accepted=True
        if k=='charge':
            assert accepted and x['turn']==t and x['status']==200
            r=json.loads((p/f'{t}.response').read_bytes());u=r['usage']
            assert u['prompt_tokens']==pending['expected']==r['timings']['cache_n']+r['timings']['prompt_n'] and u['total_tokens']==pending['expected']+u['completion_tokens']
            total+=u['total_tokens'];assert x['spent']==total
            stats[-1].update(received=1,total=u['total_tokens'],generated=u['completion_tokens'],cached=r['timings']['cache_n'])
            tools[-1].update(c['function']['name'] for c in r['choices'][0]['message'].get('tool_calls') or [])
            pending=None
        if k=='dispatch':stats[-1].update([linked[x['execution']]['status']])
    assert pending==e[-2] and not accepted and not (p/f'{t}.response').exists()
    return dict(run=p.name,verified=len(linked),received_total=total,phases=stats,tools=tools,
        elapsed_s=(e[-1]['wall_ns']-next(x['wall_ns'] for x in e if 'wall_ns' in x))/1e9,
        unreturned=dict(turn=t,wire=pending['wire'],usage=None),termination='researcher interrupted pending inference')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
