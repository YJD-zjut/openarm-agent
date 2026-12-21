"""Local fresh trials. R04S230 only is a developer-authored Workspace control."""
import sys
from r04b_refresh import Refresh
from r04a_pair import PAIRS
from r03f_evidence import events,root

class Tasks(Refresh):
    phase_check=True
    def indexed(self,w):
        w=super().indexed(w)
        h,*rest=w['messages']
        return dict(w,messages=[dict(h,content=h['content']+' edge_or_missing refers only to fewer than nine valid depths in a 3x3 patch. Full count does not establish a single surface or object. depth_span_m is the axial depth range of valid samples.'),*rest])

class Direct(Tasks):
    @property
    def model_tools(self):
        return [t for t in super().model_tools if t['function']['name']!='workspace']

GOALS={
    'hold':'Pick up the red cube, lift it clear of the table by more than 3 cm and keep holding it.',
    'carry':'Pick up the yellow rectangular box, lift it clear of the table by more than 3 cm, shift it by 4 cm in the negative world Y direction and keep holding it.',
    'place':'Pick up the blue cube, lift it clear of the table by more than 3 cm, move it at least 5 cm in the positive world Y direction, leave it on the table and withdraw your hand.'}
CASES={'R04S231':('R04G','red cube',Tasks,'hold'),
       'R04S232':('R04F','yellow rectangular box',Direct,'carry'),
       'R04S233':('R04E','blue cube',Tasks,'place'),
       'R04S234':('R04G','red cube',Direct,'hold'),
       'R04S235':('R04F','yellow rectangular box',Tasks,'carry'),
       'R04S236':('R04E','blue cube',Direct,'place')}

def register(tag):
    scene,label,policy,key=CASES[tag]
    if tag in PAIRS:raise ValueError('duplicate')
    PAIRS[tag]=(scene,label,policy)
    return GOALS[key]+' Report the actual outcome and any uncertainty.'

def partial(s,tag):
    if tag!='R04S230':raise ValueError(tag)
    s.source='deterministic'
    log=events('R04S104')
    assert log[-1]['kind']=='end' and not log[-1]['locked'] and not log[-1]['unknown']
    calls=[x['intent'] for x in log if x['kind']=='decision' and x['intent']['name']=='move']
    src=root/'R04S104'/'evaluation/trace.jsonl'
    for i,expected in enumerate([64,118,172,189]):
        call=calls[i]
        ack,=[x['result'] for x in log if x['kind']=='receipt' and x['call_id']==call['call_id']]
        assert ack['steps']==expected and ack['status']==('partial' if i<3 else 'motion_completed')
        if i<3:assert ack['permission']=='new_check'
        command="call('move',"+','.join(k+'='+repr(v) for k,v in call['args'].items())+")"
        code="b=call('read_body_state')\nresult="+command+"\nc=call('read_body_state')"
        rec=s.actor('control'+str(i),'workspace',dict(key='historical'+str(i),code=code))
        if s.unknown or s.current()['locked']:return
        assert rec['composition']['execution_summary']==('partial' if i<3 else 'reported_motion_completed'),rec
        assert [x['tool'] for x in rec['components']]==(['read_body_state','move']+([] if i<3 else ['read_body_state']))
        assert s.current()['steps']==expected
        assert (s.arm.run/'evaluation/trace.jsonl').read_bytes().splitlines()==src.read_bytes().splitlines()[:expected]
        s.event('workspace_prefix',tag=tag,parent='R04S104',steps=expected,composition=rec['composition'])

if __name__=='__main__':
    from r03g_open import run
    from r03g_probe import control
    if not __debug__:raise RuntimeError()
    tag,=sys.argv[1:]
    if tag=='R04S230':control(tag,partial,Tasks,scene='R04D')
    else:run(tag,task_override=register(tag))
