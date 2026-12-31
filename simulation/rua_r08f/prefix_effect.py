"""Local, post-exit evidence around a nominated boundary. No recommended stop."""
from pathlib import Path
from collections import Counter
from math import dist
import json,sys
from rua_r05.placement_windows import placement,partition
from rua_r06.release_withdrawal import measure as withdrawal
from rua_r06.reconcile import check,lines
from rua_r05.exchanges import panda
from .episode_check import run_dir
from .ledger import digest


def window(tag,turn):
    d=run_dir(tag)
    ev=lines(next(d.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end' and not ev[-1]['unknown'],'not a closed run')
    actions=lines(d/'control/audit.jsonl')
    panda(ev,actions)
    m=next(i for i,v in enumerate(ev) if v['kind']=='research_followup')
    n=next(i for i,v in enumerate(ev) if v['kind']=='preflight' and v['turn']==turn)
    check(m<n,'not second goal')
    pre=ev[m:n]
    rr=lines(d/'evaluation/a11.jsonl')
    _,series=partition(rr,ev[:m],ev[m:])
    h=next(v for v in reversed(pre) if v['kind']=='dispatch')['execution']
    stop,=[i for i,v in enumerate(series) if v['key'][0]==h and v['terminal']]
    initial=series[:stop+1]
    subsequent=series[stop:]
    pose=initial[-1]['objects']['21']['xyz']
    steps=next(v['end']for v in actions if v['receipt']['execution']==h)
    measurement=placement(initial,21)
    for k in ('first_high_time_s','dy_since_high_m','tcp_withdrawal_m'):
        measurement.pop(k)
    moments=[]
    after=[]
    for i,v in enumerate(ev):
        if v['kind']=='preflight':
            which=v['turn']
            if which>=turn:
                reply=json.loads((d/f'{which}.response').read_bytes())
                after.append(reply['usage'])
                q=reply['choices'][0]['message']
                moments.append([which,[a['function']['name']for a in q.get('tool_calls') or []]])
    check(sum(a['total_tokens'] for a in after)==[x for x in ev if x['kind']=='charge'][-1]['spent']-ev[n]['spent'],'late cost')
    moves=[x for x in ev[n:] if x['kind']=='dispatch']
    ms=json.loads((d/f'{turn}.wire').read_bytes())['messages']
    text=ms[2]['content']
    index=json.JSONDecoder().raw_decode(text.partition('record. ')[2])[0]
    relevant={a['execution'] for a in pre if a['kind']=='dispatch'}
    present=[a for a in index if a.get('execution') in relevant and 'historical_boundary_only' in a]
    return dict(run=d.name,turn=turn,step=steps,execution=h,second_goal_through_boundary=measurement,
        releases=withdrawal(pre,initial)['releases'],wire_sha=digest(d/f'{turn}.wire'),
        archive_chars=len(text),index_rows=len(index),available=present,
        later=dict(dispatches=len(moves),inputs=actions[-1]['end']-steps,peak_displacement_from_boundary_m=
          max(dist(pose,r['objects']['21']['xyz']) for r in subsequent),
          distinct_calls=Counter(k for _,action in moments for k in action),requests=len(after),
          seconds_since_preflight=(ev[-1]['wall_ns']-ev[n]['wall_ns'])/1e9,
          tokens=sum(a['total_tokens'] for a in after),generated=sum(a['completion_tokens'] for a in after),
          final_first_violation=actions[-1]['receipt'].get('first'),final_hand_pairs=subsequent[-1]['fingers']),
        scope='Selected retrospectively after first withdrawal and subsequent observation, before renewed approach. Historical facts available, use unproven. Not a terminal score or counterfactual savings.')


if __name__=='__main__':
    print(json.dumps([window('S015',45),window('SF024',61)],allow_nan=False,indent=1))
