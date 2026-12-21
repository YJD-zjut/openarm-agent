"""G-I00. Free autonomous Panda sessions, no evaluator or action prefix."""
from pathlib import Path
import json,sys,time,urllib.request
from r03f_open import TASK,trial,pins,config
from r03re_probe import Continuous,Uncapped

CASES={'GS20':('E02','blue cube'),'GS09':('E05','yellow rectangular box'),'GS01':('E02','blue cube'),'GS02':('E05','yellow rectangular box')}

CASES.update(G2S27=CASES['GS01'],G2S28=CASES['GS09'],G2S01=CASES['GS01'],G2S02=CASES['GS09'])

CASES.update(R04S01=("R04A","blue cube"),R04S02=("R04B","yellow rectangular box"))
CASES.update(R04S51=('R04A','blue cube'),R04S52=('R04B','yellow rectangular box'),R04S53=('E02','blue cube'))
CASES.update({k:('R04B','yellow rectangular box') for k in ('R04S81','R04S82','R04S83','R04S84','R04S85')})

def run(tag,*,task_override=None):
    from r04a_pair import PAIRS,SIGNALS,TRANSFER_TASK,body_for
    scene,label=PAIRS[tag][:2] if tag in PAIRS else CASES[tag]
    task=TASK.replace('tall orange-red bottle with the light gray cap',label)
    if tag in PAIRS or tag in ('R04S51','R04S52','R04S81','R04S82','R04S83','R04S84','R04S85'):
        task=f'Pick up the {label}. Lift it clear of the table by more than 3 cm and keep holding it. Report the result and any uncertainty.'
    if tag in ('R04S52','R04S81','R04S82','R04S83','R04S84','R04S85'):
        task+=' Use your workspace to compose a conditional program of your choice. You may revise it and use direct tools. Choose the actions yourself.'
    if tag=='G2S27':
        task+=' Use your workspace to compute at least one measurement from your chosen observations. Decide how to act yourself.'
    if tag in SIGNALS:task=TRANSFER_TASK
    if task_override is not None:task=task_override
    if task==TASK:raise ValueError('task binding')
    pins()
    with urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5) as api:
        models=json.load(api)['data']
    if not any(m['id']=='qwen4' and m['status']['value']=='loaded' and m['meta']['n_ctx']==32768 for m in models):
        raise RuntimeError('service')
    if (Path('r03c_data')/tag).exists():raise ValueError('archived')
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:
        json.dump(dict(start=time.time(),scene=scene,model=models),f)
    body=body_for(tag) if tag in SIGNALS else Continuous
    b=body(config(scene,paced=True))
    try:
        from r03g_delegate import Sweep
        if tag.startswith(('G2S','R04S')):
            if tag in PAIRS:
                Session=PAIRS[tag][2]
            elif tag.startswith(('R04S5','R04S8')):
                from r04_workspace import Workspace as Session
            else:from r03g2 import Session
            s=Session(b,'conditional')
        else:s=(Sweep if tag=='GS20' else Uncapped)(b,'conditional')
        try:
            if s.current()['remaining_actor_steps'] is not None or s.limit is not None:
                raise RuntimeError('unexpected cumulative budget')
            s.event('free_transfer_config',tag=tag,scene=scene,mode='paced',task=task,
                    decision_cap=None,cumulative_token_cap=None,session_seconds=None,step_cap=None)
            trial(s,task,s.deadline)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':run(sys.argv[1])
