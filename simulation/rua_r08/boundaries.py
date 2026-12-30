"""Offline evidence at actual decision boundaries. No early success or online cutoff."""
from pathlib import Path
import json,sys
from rua_r05.placement_windows import placement

def audit(p):
    ev=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).open()))
    rows=list(map(json.loads,(p/'evaluation/a11.jsonl').open()))
    stops={r['key'][0]:i for i,r in enumerate(rows) if r['terminal']}
    begin=stops['init']
    target=19
    out=[]
    for e in ev:
        if e['kind']=='preflight':turn=e['turn']
        if e['kind']=='research_followup':
            begin=end
            target=21
        if e['kind']!='dispatch':continue
        key=e['execution']
        if key not in stops:
            out.append(dict(turn=turn,execution=key,unconfirmed=True))
            break
        end=stops[key]
        x=rows[end]
        out.append(dict(turn=turn,execution=key,cmd=e['cmd'],target=target,tcp=x['tcp'],
            fingers=x['fingers'],xyz=x['objects'][str(target)]['xyz'],
            prefix=placement(rows[begin:end+1],target)))
    checks=[]
    accepted={e['wire'] for e in ev if e['kind']=='delivery' and e['accepted_response']}
    for e in ev:
        if e['kind']!='preflight' or e['wire'] not in accepted or e['turn']<43:continue
        wire=json.loads((p/f"{e['turn']}.wire").read_bytes())
        refs=[]
        for m in wire['messages']:
            t=m['content']
            if m['role']=='user' and isinstance(t,str) and t.startswith('Historical references'):
                records,_=json.JSONDecoder().raw_decode(t[t.index('[{'):])
                for x in records:
                    hist=x.get('historical_boundary_only')
                    if hist and x.get('execution') in [row['execution'] for row in out if row['turn'] in (41,42)]:
                        refs.append(x)
        checks.append(dict(turn=e['turn'],history=refs))
    return dict(boundaries=out,delivered_history=checks)

if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
