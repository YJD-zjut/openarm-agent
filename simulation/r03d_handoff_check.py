"""Offline physical handoff contrast. No model, no physics, no supervision."""
import json
import math
from pathlib import Path

def read(tag):
    p=Path('r03c_data')/tag
    trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
    ledger,=p.glob('?'*32+'.jsonl')
    bodies={}
    for event in map(json.loads,ledger.read_bytes().splitlines()):
        if event['kind']=='receipt' and 'body' in event['result']:
            b=event['result']['body']
            bodies[b['steps']]=b
    return trace,bodies

def compare():
    ref,_=read('D05')
    results={}
    for tag,n in [('D07-1',47),('D07-2',57),('D08-1',47),('D08-2',57),('D09',47)]:
        t,b=read(tag)
        if len(t)<=n or t[:n]!=ref[:n]:raise ValueError('different history '+tag)
        u=[json.loads(row)['u'] for row in t[n:]]
        summary=json.loads(Path('r03c_data',tag+'.json').read_bytes())
        results[tag]=dict(steps=len(t),prefix=n,verdict=summary['verdict'],
            first=summary['commands'][-1]['receipt']['first'],
            states=[dict(step=k,gap_mm=1000*v['gap_m'],opposed=v['contact_checks']['opposed_recent'],
                         tcp_drift_mm=1000*math.dist(v['eef'],b[n]['eef'])) for k,v in b.items() if k>=n])
        if n==47:
            at=0 if tag=='D07-1' else 12
            if u[at:at+12]!=[[0]*6+[1]]*12:raise ValueError('closure '+tag)
            if tag=='D09' and u[:12]!=[[0]*6+[-1]]*12:raise ValueError('open')
            if tag=='D08-1' and (not any(any(row[:6]) for row in u[:12]) or
                                any(row[6]!=0 for row in u[:12])):raise ValueError('hold')
    return results

if __name__=='__main__':print(json.dumps(compare(),indent=2))
