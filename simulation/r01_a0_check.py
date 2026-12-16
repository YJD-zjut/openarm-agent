"""No generation or integration. Exercise actual template and archived camera tensors."""
from pathlib import Path
from types import SimpleNamespace
import hashlib,json
import numpy as np
from harness01.context import post,count
from r01_a0 import ROOT,START,TASK,FORMAT,TOOLS,request,view,execute
from r01_api import resolve

body=json.loads((START/'start.json').read_text())
body.update(id='offline',locked=False,status='confirmed')
body['gap_m']=float(np.ptp(body.pop('jaw')))
session=SimpleNamespace(current=lambda:body,log=SimpleNamespace(op=0),
                        call=lambda cid,name,args,state:resolve(args,body))
for label,record in [('A',ROOT/'alt/command.json'),('B',START/'command.json')]:
    action=execute(session,'move_view',dict(view=label),'probe')
    assert {k:action[k] for k in ('xyz','quat')}==json.loads(record.read_text())
    print(label,'command exact')
for name,args,op in [('gripper',{},0),('move_view',dict(view='C'),0),('move_view',dict(view='B'),1)]:
    session.log.op=op
    try:
        execute(session,name,args,'bad')
        raise AssertionError
    except ValueError:
        print(name,args,op,'rejected')
source=Path('runs/13ca6ab33558428195bf22da03bda735')
session.arm=SimpleNamespace(data=np.load(source/'1.npz'))
session.snapshot=dict(snapshot_id='offline',state_id='offline',eef=body['eef'],quat=body['quat'])
messages=[dict(role='system',content=FORMAT),dict(role='user',content=TASK),view(session)]
for tools in ([],TOOLS[:1],TOOLS):
    payload=request(messages,tools)
    prompt=post('/apply-template',payload)['prompt']
    print(len(tools),count(payload),hashlib.sha256(prompt.encode()).hexdigest())
    assert 'cream cheese' not in prompt.lower() and '1.30749386' not in prompt
