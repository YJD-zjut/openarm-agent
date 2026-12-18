"""EXP02-D1 empty-hand inspection. Same in-flight snapshot, task and tools."""
import sys
import numpy as np
from r03c_clock import Body, Timed, pins, trial, prefix, request, read, message, SYSTEM, tools

TASK = ('Inspect the short dark brown bottle with the reddish-brown cap from the wrist camera. '
        'Decide whether its cap is visible in the wrist image after the commanded move. '
        'Report your evidence and uncertainty. Do not touch or grasp anything.')

def reader(run,task=TASK,paired=False):
    info=read(run)
    with np.load(run/'tap.npz') as tap:
        image=message(tap)
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=1024,
        messages=[dict(role='system',content=SYSTEM+' The authorized program moves in four segments ending at the stated target.'),
                  dict(role='user',content=task),image],tools=[tools[i] for i in (0,2,3)])
    return request(run,wire,info,1,0,paired=paired)

def run(mode,task=TASK,report_slot=False,paired=False):
    if mode not in ('D0','D1','D2'):raise ValueError(mode)
    pins()
    b=Body(dict(fixture14=4102,initial=0,r03=True,r02_hand=True,r02_clock=mode))
    try:
        s=Timed(b,'plan')
        try:trial(s,mode,prefix=prefix,reader=lambda path:reader(path,task,paired),report_slot=report_slot,paired=paired)
        finally:s.close()
    finally:b.close()

SECOND_VIEW = ('Obtain a different wrist viewpoint for inspecting the short dark brown bottle '
               'with the reddish-brown cap, distinct from the already commanded endpoint. '
               'Choose the viewpoint yourself. Do not touch or grasp anything. '
               'Report what the new wrist image shows and any uncertainty.')

if __name__=='__main__':
    if sys.argv[2:]==['second']:run(sys.argv[1],SECOND_VIEW)
    elif sys.argv[2:]==['report']:run(sys.argv[1],SECOND_VIEW,True)
    elif sys.argv[2:]==['paired']:run(sys.argv[1],SECOND_VIEW,True,True)
    elif len(sys.argv)==2:run(sys.argv[1])
    else:raise ValueError('unknown task')
