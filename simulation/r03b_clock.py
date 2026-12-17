"""B07 timed reuse of verified B03 prefix. No evaluation data read during handoff."""
from r02e_duplex import Inspection,Body,pins,trial
from r02_live import read,request,tools,SYSTEM,TASK,message
from r02_loop import clear
from pathlib import Path
import json,sys,numpy as np

def reader(run):
    info=read(run)
    with np.load(run/'tap.npz') as p:image=message(p)
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,
        messages=[dict(role='system',content=SYSTEM+' The commanded move uses four segments ending at the stated target.'),dict(role='user',content=TASK),image],
        tools=[tools[i] for i in (0,2,3)])
    return request(run,wire,info,1,0)

def prefix(s):
    cmds=[json.loads(l)['cmd'] for l in Path('r03b_data/segments/control/audit.jsonl').read_text().splitlines()][1:]
    assert len(cmds)==4 and cmds[-1]['xyz']==[.076,-.09,.2]
    for i,cmd in enumerate(cmds):
        clear(s)
        r=s.actor('seg'+str(i),'move',dict(frame='world',xyz_m=cmd['xyz'],yaw_world_rad=0))
        if r['status']!='motion_completed':return r
    return r

if __name__=='__main__':
    mode=sys.argv[1]
    assert mode in ['D1','D2']
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_clock=mode))
    try:
        s=Inspection(b,'S5')
        try:trial(s,mode,prefix=prefix,reader=reader)
        finally:s.close()
    finally:b.close()
