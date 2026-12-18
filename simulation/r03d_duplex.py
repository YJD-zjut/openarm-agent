"""EXP02-D1 empty-hand inspection. Same in-flight snapshot, task and tools."""
import sys
import numpy as np
from r03c_clock import Body, Timed, pins, trial, prefix, request, read, message, SYSTEM, tools

TASK = ('Inspect the short dark brown bottle with the reddish-brown cap from the wrist camera. '
        'Decide whether its cap is visible in the wrist image after the commanded move. '
        'Report your evidence and uncertainty. Do not touch or grasp anything.')

def reader(run):
    info=read(run)
    with np.load(run/'tap.npz') as tap:
        image=message(tap)
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=1024,
        messages=[dict(role='system',content=SYSTEM+' The authorized program moves in four segments ending at the stated target.'),
                  dict(role='user',content=TASK),image],tools=[tools[i] for i in (0,2,3)])
    return request(run,wire,info,1,0)

if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('D0','D1','D2'):raise ValueError(mode)
    pins()
    b=Body(dict(fixture14=4102,initial=0,r03=True,r02_hand=True,r02_clock=mode))
    try:
        s=Timed(b,'plan')
        try:trial(s,mode,prefix=prefix,reader=reader)
        finally:s.close()
    finally:b.close()
