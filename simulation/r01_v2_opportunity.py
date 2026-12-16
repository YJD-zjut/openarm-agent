"""Scripted interface check. No physics, no model generation."""
import json
import tempfile
from pathlib import Path
import numpy as np
from r01_deadline import TimedSession
from r01_v2_protocol import dispatch
from r01_v2_plan import images, prompt, request, check_budget, allowed


class Packets:
    locked=False
    i=0
    def __init__(self,folder):
        self.run=folder
        self.index=0
        self.steps=10

    def gap(self):
        return np.ptp(self.data['jaw'])

    def frame(self,cmd):
        if cmd is not None:
            self.index+=1
            self.steps+=54
        source=('b0295acfd0144188920637d9db2df539' if self.index==1
                else '5627a8dca80e4249b0f0f1873cca9b61')
        with np.load(Path('runs')/source/('3.npz' if self.index else '1.npz')) as packet:
            self.data=dict(packet)
        self.data.update(steps=self.steps,time=self.steps*.05,error='')
        self.i+=1


with tempfile.TemporaryDirectory() as tmp:
    session=TimedSession(Packets(Path(tmp)),'script','deterministic',118)
    pose='start'
    messages=prompt(images(pose,1,'red'))
    used=0
    for i,goal in enumerate(('A',None,'B',None,'answer')):
        payload=request(messages,allowed('choice',pose))
        count=check_budget(payload,used)
        used+=count+4096
        print(i+1,pose,count,used,session.current()['steps'])
        if goal=='answer':
            break
        name='move_view' if goal else 'observe'
        args={'view':goal} if goal else {}
        cid=f'test_{i}'
        messages.append(dict(role='assistant',tool_calls=[dict(id=cid,type='function',
            function=dict(name=name,arguments=json.dumps(args)))]))
        pose,result=dispatch(session,'choice',pose,cid,name,args)
        assert result['status']==('motion_completed' if goal else 'read')
        messages.append(dict(role='tool',tool_call_id=cid,content=json.dumps(result)))
        if not goal:
            messages.append(dict(role='user',content=images(pose,1,'red')))
    assert session.log.op==2 and session.current()['steps']==118
    session.close()
