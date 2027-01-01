"""R08 F083. Read-only controls. Replay *only* received historical inputs, never motion."""
from pathlib import Path
import json
import sys
from . import pad_probe as study
from .episode_check import run_dir,check,digest,lines
from .approach_review import sealed
from .photo_pair import Frames
from r04b_window import room

BASE=(('SF078',49),('SF024',61),('S015',45),
      ('SF078',42),('SF024',55),('SF078',52),
      ('SF071',10),('SF078',64),('SF078',34))
ORDERS=(('raw','repeat','pinned'),('pinned','raw','repeat'),('repeat','pinned','raw'),
        ('repeat','raw','pinned'),('pinned','repeat','raw'),('raw','pinned','repeat'),
        ('raw','repeat','pinned'),('pinned','raw','repeat'),('repeat','pinned','raw'))
JOB=Path('runs/r08-jobs/R08F083')
OUT=Path('rua_r08f/F083')


def input_at(tag,t):
    root=run_dir(tag)
    verify=sealed(root,Path('rua_r08/results/R08S015' if tag=='S015' else 'rua_r08f/'+tag[1:]))
    ledger,=root.glob('?'*32+'.jsonl')
    rows=lines(verify(ledger.name))
    cursor=Frames()
    source=None
    for e in rows:
        if e['kind'] in ('current_user_task','research_followup'):source=None
        cursor.record(e['kind'],e['id'],e)
        if e['kind']=='preflight':
            pre=e
            if pre['turn']==t:break
        if e['kind']=='delivery' and e['accepted_response'] and cursor.anchor is None:
            path=verify(str(pre['turn'])+'.wire')
            check(e['wire']==pre['wire']==digest(path),'source delivery')
            cursor.accepted(json.loads(path.read_bytes()))
            if cursor.anchor:source=dict(turn=pre['turn'],wire=pre['wire'])
    else:raise ValueError('no such prefix')
    path=verify(str(t)+'.wire')
    check(source and pre['wire']==digest(path) and
          len([e for e in rows if e['kind']=='charge' and e['turn']==t])==1,'source')
    wire=json.loads(path.read_bytes())
    check(wire['max_tokens']==room(pre['expected']),'model settings')
    pinned,old=cursor.pair(wire)
    repeat,new=cursor.pair(wire,'repeat')
    check(old and new and old['photos'][1]==new['photos'][0]==new['photos'][1],'no pair')
    return dict(raw=wire,pinned=pinned,repeat=repeat),dict(tag=tag,turn=t,expected=pre['expected'],
        wire=pre['wire'],source=source,ledger=digest(ledger),pinned=old,repeat=new)


def plan():
    return study.plan(BASE,ORDERS,input_at)


def review():
    return study.review(JOB,OUT,BASE,input_at)


if __name__=='__main__':
    if sys.argv[1]=='plan':
        print(json.dumps(plan(),indent=1))
    elif sys.argv[1]=='run':
        study.run(JOB,OUT,BASE,input_at,plan)
    elif sys.argv[1]=='export':
        study.export(JOB,OUT,review)
    elif sys.argv[1]=='review':
        print(json.dumps(review(),indent=1,allow_nan=False))
    else:raise SystemExit(2)
