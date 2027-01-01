"""F086 historical Panda probe. Independent replies only, no action executor."""
import json
import sys
from pathlib import Path

from . import pad_probe as study
from .approach_review import sealed
from .episode_check import run_dir,check,digest,lines
from .past_action import PreviousAction
from r04b_window import room

BASE=(('SF078',49),('SF024',52),('S015',45),
      ('SF078',42),('SF024',61),('SF078',52),
      ('SF063',25),('SF078',64),('SF024',55))
ORDERS=(('raw','receipt','comment'),('comment','raw','receipt'),('receipt','comment','raw'),
        ('receipt','raw','comment'),('comment','receipt','raw'),('raw','comment','receipt'),
        ('raw','receipt','comment'),('comment','raw','receipt'),('receipt','comment','raw'))
JOB=Path('runs/r08-jobs/R08F086')
OUT=Path('rua_r08f/F086')


def input_at(tag,t):
    root=run_dir(tag)
    verify=sealed(root,Path('rua_r08/results/R08S015' if tag=='S015' else 'rua_r08f/'+tag[1:]))
    ledger,=root.glob('?'*32+'.jsonl')
    rows=lines(verify(ledger.name))
    cursor=PreviousAction()
    for e in rows:
        cursor.event(e['kind'],e['id'],e)
        if e['kind']=='preflight':
            pre=e
            if pre['turn']==t:break
        if (e['kind']=='delivery' and e['accepted_response'] and cursor.last
                and cursor.last[0] in e['receipt_ids']):
            path=verify(str(pre['turn'])+'.wire')
            check(e['wire']==pre['wire']==digest(path),'delivery')
            cursor.accepted(json.loads(path.read_bytes()))
    else:raise ValueError('missing prefix')
    path=verify(str(t)+'.wire')
    check(pre['wire']==digest(path) and
          len([e for e in rows if e['kind']=='charge' and e['turn']==t])==1,'source')
    raw=json.loads(path.read_bytes())
    check(raw['max_tokens']==room(pre['expected']),'model settings')
    one,a=cursor.render(raw,'receipt')
    two,b=cursor.render(raw,'comment')
    check(a and b and a['source_wire']==b['source_wire'] and a['indices']==b['indices'],'missing '+tag+'#'+str(t))
    return dict(raw=raw,receipt=one,comment=two),dict(tag=tag,turn=t,expected=pre['expected'],wire=pre['wire'],
                ledger=digest(ledger),receipt=a,comment=b,utterance=cursor.note['comment'])


def plan():
    return study.plan(BASE,ORDERS,input_at)


def review():
    return study.review(JOB,OUT,BASE,input_at)


if __name__=='__main__':
    if sys.argv[1]=='plan':print(json.dumps(plan(),indent=1))
    elif sys.argv[1]=='run':study.run(JOB,OUT,BASE,input_at,plan)
    elif sys.argv[1]=='export':study.export(JOB,OUT,review)
    elif sys.argv[1]=='review':print(json.dumps(review(),indent=1,allow_nan=False))
    else:raise SystemExit(2)
