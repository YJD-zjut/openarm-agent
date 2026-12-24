"""Offline windows anchored at actual gripper operations, including repeated grasps."""
import json,sys
from pathlib import Path


def inspect(root):
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    raw=(root/'evaluation/a11.jsonl').read_bytes()
    rows=list(map(json.loads,raw[:raw.rfind(b'\n')].splitlines()))
    out=[]
    first=next(i for i,r in enumerate(rows) if r['terminal'])
    goal=None
    for e in events:
        if e['kind'] in ('current_user_task','research_followup'):
            goal=e['id']
        if e['kind']!='dispatch' or 'grip' not in e['cmd']:continue
        inds=[i for i,r in enumerate(rows) if r['key'][0]==e['execution']]
        if not inds or not rows[inds[-1]]['terminal']:continue
        end=rows[inds[-1]]
        out.append(dict(task=goal,execution=e['execution'],command=e['cmd'],t=end['time'],
                        objects={b:dict(center_m=end['objects'][b]['xyz'],
                            links=end['objects'][b]['links'],
                            displacement_from_initial_mm=[1000*(y-x) for x,y in zip(
                                rows[first]['objects'][b]['xyz'],end['objects'][b]['xyz'])])
                            for b in ('19','21')},fingers=end['fingers']))
    return out

if __name__=='__main__':
    print(json.dumps(inspect(Path(sys.argv[1])),indent=2))
