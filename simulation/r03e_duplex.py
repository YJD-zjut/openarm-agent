"""ES08 matched D1/D2. Reuse publisher, verified prefix and single protected writer."""
import json,sys
import numpy as np
from r03d_duplex import Timed,Body,read,pins,prefix,trial,message,request,tools,SYSTEM
from r03e_boxes import timed
from rua_perception.observation import Identity,Observation
from rua_perception.state import SelfWorld
from rua_e.evidence import state

TASK=('Obtain a different wrist viewpoint for inspecting the blue cube, distinct from the '
      'already commanded endpoint. Choose the viewpoint yourself. Do not touch or grasp '
      'anything. Report what the new wrist image shows and any uncertainty.')

def packet(tap):
    measured=dict(state_id='tap16',body_id='Panda',frame='world',time_s=float(tap['time']),
                  tcp_m=tap['eef'].tolist(),quat_xyzw=tap['quat'].tolist(),
                  velocity_m_s=tap['velocity'].tolist())
    memory=SelfWorld()
    memory.record_body(measured)
    pair=message(tap)
    for c in ('agentview','robot0_eye_in_hand'):
        i=Identity('capture16','tap16',c,measured['time_s'],'world','clock')
        memory.attach(Observation(i,tap[c],tap[c+'_z'],tap[c+'_K'],tap[c+'_T'],measured))
        evidence=state(memory,'capture16',c,None)
        if evidence['body']['measurement']!=measured:raise ValueError('body mismatch')
    pair['content'][0]['text']=json.dumps(dict(at_capture=measured,jaw=tap['jaw'].tolist(),
        cameras=['agentview','robot0_eye_in_hand'],current_at_decision='unknown'),allow_nan=False)
    return pair

def reader(run):
    info=read(run)
    with np.load(run/'tap.npz') as z:image=packet(z)
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=1024,
        messages=[dict(role='system',content=SYSTEM+' The authorized program moves in four segments ending at the stated target.'),
                  dict(role='user',content=TASK),image],tools=[tools[i] for i in (0,2,3)])
    return request(run,wire,info,1,0,paired=True)

def run(mode):
    pins()
    b=Body(timed('E02',mode))
    try:
        s=Timed(b,'plan')
        try:trial(s,mode,prefix=prefix,reader=reader,report_slot=True,paired=True)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':run(sys.argv[1])
