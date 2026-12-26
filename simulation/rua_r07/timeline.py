"""Offline diagnostics only. Never infer intent or identity from pixel counts."""
import json,sys
from pathlib import Path
import numpy as np
from rua_r06.reconcile import lines
def timeline(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    clock=lines(root/'clock.jsonl')
    x=next((c for c in clock if c['kind']=='renderer_change_after_sample'),None)
    if not x:return None
    frames=[c for c in clock if c['kind']=='publish']
    after=next((i for i,p in enumerate(frames) if p['step']>x['step']),None)
    if after is None or not after:return dict(change=x,pair=None)
    pair=[]
    for p in frames[after-1:after+1]:
        with np.load(root/f"r05-frame-{p['step']}.npz") as z:
            a=z['agentview'].astype(float)
            r,g,b=a.transpose(2,0,1)
            pick=(b>r+50)&(b>g+50) if p['step']<=x['step'] else (r>b+50)&(r>g+50)
            y,u=np.where(pick)
            pair.append(dict(step=p['step'],sim=p['sim'],capture=int(z['capture_ns']),pixels=len(y),
                             bbox=[int(v) for v in (u.min(),y.min(),u.max(),y.max())] if len(y) else None))
    t=pair[-1]['capture']
    w=next((e for e in events if e['kind']=='latest_window' and x['step'] in range(e['start']+1,e['end']+1)),None)
    if not w:return dict(change=x,pair=pair,window=None)
    def ms(ns):return round((ns-t)*1e-6,3) if ns else None
    turns=[]
    for e in events:
        if e['kind']!='preflight' or e['wall_ns']<w['returned_ns']:continue
        turn=e['turn']
        msg=json.loads((root/f'{turn}.response').read_bytes())['choices'][0]['message']
        calls=msg.get('tool_calls') or []
        turns.append(dict(turn=turn,preflight_ms=ms(e['wall_ns']),tools=[c['function']['name'] for c in calls],
                          statement=msg.get('content')))
    later=[e for e in events if e['kind']=='dispatch' and e['wall_ns']>w['returned_ns']]
    actions=[]
    for e in later:
        pacing=next(c for c in clock if c['kind']=='pacing_boundary' and c['execution']==e['execution'])
        ctrl=next((c for c in clock if c['kind']=='input' and c['step']==pacing['step']+1),None)
        actions.append(dict(execution=e['execution'],cmd=e['cmd'],dispatch_ms=ms(e['wall_ns']),
            first_input_ms=ms(ctrl['ns']) if ctrl else None,sim=pacing['sim']))
    return dict(change=x,pair=pair,stages=[(s['step'],ms(s['ready_ns'])) for s in w['stages']],
        return_ms=ms(w['returned_ns']),turns=turns,actions=actions)
if __name__=='__main__':print(json.dumps(timeline(Path(sys.argv[1])),indent=2))
