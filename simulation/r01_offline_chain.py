"""Zero integration. Synthetic worker plus historical pixels and scripted tool calls."""
import base64
import io
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch
import mujoco
import numpy as np
from PIL import Image
from r01_scope import Scope, REV
from r01_short import run, Session, CAMS


class Replay:
    isolated_r01 = True
    audit_revision = REV
    locked = False
    i = 0

    def __init__(self, root, source):
        self.run = root
        self.source = source
        self.load(0)
        self.images={k:v.copy() for k,v in self.data.items() if k.startswith(CAMS)}
        scope = self.scope = Scope.__new__(Scope)
        scope.m = mujoco.MjModel.from_xml_string('<mujoco/>')
        scope.d = mujoco.MjData(scope.m)
        scope.copy = mujoco.MjData(scope.m)
        scope.width = 1
        scope.parts = {}
        scope.block = False
        scope.seen = set()
        scope.path = root/'mirror.jsonl'
        scope.journal = root/'control'/'audit.jsonl'
        scope.journal.parent.mkdir()
        self.record('init',None,0,'init')

    def load(self,index):
        with np.load(self.source/f'{index}.npz') as frame:
            self.data = dict(frame)
        self.data['error']=''

    def gap(self):
        return np.ptp(self.data['jaw'])

    def frame(self,cmd):
        assert cmd is None
        if self.i:
            # Historical motion packets contain proprioception only. Inject marked test pixels.
            self.data.update(self.images)
            for cam in CAMS:
                self.data[cam]=255-self.images[cam]
        self.i += 1

    def record(self,execution,cmd,start,action):
        scope=self.scope
        scope.begin((execution,REV),action,None,start,cmd)
        end=int(self.data['steps'])
        for index in range(1,end-start+1):
            scope.sample(scope.d,(index,1))
        return json.loads(scope.finish(end,''))

    def dispatch_checked(self,execution,cmd,start):
        self.load(2)
        return self.record(execution,cmd,start,'close')


if __name__=="__main__":
    root,source=map(Path,sys.argv[1:])
    root.mkdir()
    arm=Replay(root,source)
    session=Session(arm,'offline-script','deterministic',100)
    actions=iter([('gripper',{'command':'close'}),('observe',{}),('gripper',{'command':'hold'}),None])
    
    
    def scripted(payload,folder,send):
        action=next(actions)
        msg=dict(role='assistant',content='')
        if action:
            name,args=action
            msg['tool_calls']=[dict(id='call'+str(len(payload['messages'])),type='function',
                                    function=dict(name=name,arguments=json.dumps(args)))]
        return dict(choices=[dict(message=msg,finish_reason='tool_calls' if action else 'stop')])
    
    
    from harness01.context import invoke
    with patch('harness01.context.count',return_value=1), patch('r01_short.invoke',
            side_effect=lambda p,f,s:invoke(p,f,lambda wire:scripted(wire,f,s))):
        assert run(session,'jaw',time.monotonic())=='text'
    session.close()
    assert arm.scope.journal.read_bytes()==arm.scope.path.read_bytes()
    for line in (root/'context.jsonl').read_text().splitlines():
        wire=json.loads((root/(json.loads(line)['wire']+'.wire')).read_bytes())
        messages=wire['messages']
    views=[m['content'] for m in messages if isinstance(m['content'],list)]
    receipts=[json.loads(m['content']) for m in messages if m['role']=='tool']
    assert [r['status'] for r in receipts]==['motion_completed','read','not_started']
    assert len(views)==2
    old,new=[json.loads(v[0]['text']) for v in views]
    assert old['snapshot']['snapshot_id']!=new['snapshot']['snapshot_id']==receipts[1]['snapshot_id']
    assert new['body']==receipts[1]['body']==receipts[0]['body']
    assert new['body']['steps']>old['body']['steps']
    for index,view in zip((0,2),views):
        with np.load(source/'0.npz') as frame:
            for offset,cam in zip((2,4),CAMS):
                raw=base64.b64decode(view[offset]['image_url']['url'].split(',')[1])
                assert np.array_equal(Image.open(io.BytesIO(raw)),255-frame[cam] if index else frame[cam])
    print('synthetic journal identical, frames',old['body']['steps'],new['body']['steps'],receipts[-1]['reason'])
