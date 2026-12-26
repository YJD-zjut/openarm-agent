"""Developer protocol controls; synthetic clock windows, CTX1 original images only."""
from pathlib import Path
from types import SimpleNamespace as NS
from threading import Event
from copy import deepcopy
import json,os
from unittest.mock import patch
from jsonschema import Draft202012Validator
from r04a_arguments import NotStarted
from . import continuation
from .motion_review import MotionReview,review,project,matches,save
from .watch_entry import WatchPair,WatchSingle

out=Path(os.environ['R04_OUTPUT'])
root=Path('runs/aa07a2fa5283444f83fe42083330c817')
rows=(root/'stream.jsonl').read_bytes().splitlines(keepends=True)
first,second,third,fourth=map(json.loads,rows[:4])
ref=first['reference']
checks=[]
def check(test,ok):
    assert ok,test
    checks.append(test)

for base in (continuation.Single,continuation.Pair,WatchSingle,WatchPair):
    class Candidate(MotionReview,base):
        pass
    params=dict(task='test user',semantic_port=19152)
    if 'Watch' in base.__name__:params.update(predictor=None)
    old=base(**params)
    new=Candidate(**params,review_client=lambda _:None)
    a,b=old.setup(),new.setup()
    check(base.__name__+' unchanged setup',a==b and old.sim_class==new.sim_class and old.writes==new.writes)
    for count in (0,2):
        sim=NS(ops=[None]*count,stream=NS(reference=ref))
        original=old.tools_for(sim,a[1])
        api=new.tools_for(sim,b[1])
        copy=deepcopy(api)
        changed=set()
        for item in copy:
            f=item['function']
            Draft202012Validator.check_schema(f['parameters'])
            if f['parameters']['properties'].pop('during_motion',None):
                changed.add(f['name'])
        check(f'{base.__name__}/{count}: original schema + optional review only',changed==old.writes and copy==original)
        for key,val in (('reference','wrong'),('after_s',-1),('question','  '),('after_s',True),('authorization',True)):
            req=dict(reference=ref,question='visible?')
            args=dict(after_operation=count,preview_id='preview',during_motion=req)
            new.validate_arguments(sim,'execute_grasp_attempt',args,api)
            req[key]=val
            try:new.validate_arguments(sim,'execute_grasp_attempt',args,api)
            except NotStarted as e:assert e.feedback['dispatched'] is False
            else:raise AssertionError(key)
check('pre-dispatch wire failures',True)

op,=json.loads((root/'operations.json').read_bytes())
receipt=json.loads((root/'events.json').read_bytes())['calls'][4]['result']
start=dict(run=root.name,review_id='test',reference=ref,views=['d415','d435'],operation=1,
           start_s=first['time_s'],start_ns=second['published_ns']+1,offset=len(rows[0]+rows[1]),
           mode='serial',tool=op['tool'],profile=new.profile,request=dict(question='evidence?',reference=ref))
end=dict(confirmed=True,returned_ns=fourth['published_ns']+1000,returned_s=fourth['time_s'],attempt=op['attempt_id'])
done=Event()
done.confirmed=True
done.set()
def test(dir,client,config=start):
    path=out/dir
    path.mkdir()
    res=review(root,path,config,done,client)
    return res,project(config,res,end)


def ok(data):
    assert not data['tools'] and 'max_tokens' not in data
    assert len(data['messages'][1]['content'])==5
    return dict(profile=new.profile,usage=dict(prompt_tokens=2,completion_tokens=1,total_tokens=3),
        capacity=10,choices=[dict(finish_reason='stop',message=dict(role='assistant',content='text only'))])

x,y=test('late',ok)
check('late historical only',y.get('opinion')=='text only' and not y['ready_before_return'] and
      y['authorization'] is None and y['state']==third['state_id'])
check('confirmed prefix',matches(start,[op],receipt,False))
for name,value in [('partial',True),('status','unknown'),('attempt_id','another'),
                   ('operation_number',2),('execution_unknown',True),('halted',True)]:
    check('do not link '+name,not matches(start,[op],dict(receipt,**{name:value}),False))
check('wrong tail',not matches(start,[op,op],receipt,False))
check('locked',not matches(start,[op],receipt,True))
check('wrong tool',not matches(dict(start,tool='execute_pose'),[op],receipt,False))
for k,v in [('review_id','other'),('reference','other'),('capture_ns',first['captured_ns']),
            ('publication_ns',end['returned_ns']+1),('sample_s',0)]:
    check('unbound '+k,'opinion' not in project(start,dict(x,**{k:v}),end))
check('unconfirmed no advice','opinion' not in project(start,x,dict(end,confirmed=False)))
bad=lambda _:(_ for _ in ()).throw(ConnectionError('synthetic'))
for tag,cfg,status in [('wrong_operation',dict(start,operation=2),'observation_error'),
                       ('early',dict(start,offset=0),'observation_error'),
                       ('eof',dict(start,offset=sum(map(len,rows))),'no_sample'),
                       ('lost',start,'delivery_unknown')]:
    r,m=test(tag,bad,cfg)
    check(tag,r['status']==status and 'opinion' not in m)
def invalid(data):
    result=ok(data)
    result['choices'][0]['message']['function_call']={'name':'move'}
    return result
r,m=test('write',invalid)
check('reviewer cannot dispatch',r['status']=='invalid_response' and 'opinion' not in m)
done.confirmed=False
r,m=test('stopped',bad)
check('no serial send on unknown prefix',r['status']=='prefix_unconfirmed' and 'send_ns' not in r)
save(out/'result.json',dict(developer=True,controls=checks))
print(len(checks),'controls; archived samples, not a live trial')
