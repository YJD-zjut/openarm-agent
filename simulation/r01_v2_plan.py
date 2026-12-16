"""Prepare image-only P0 and offline choice protocol. No dispatch."""
import base64
import hashlib
import json
from pathlib import Path
from r01_a0 import request, tool
from harness01.context import count, post

ROOT=Path('../../R01/v2')
QUESTION='What color is the square sticker on top of the small flat rectangular package? Answer with its color only, or UNKNOWN if you cannot tell.'
TOOLS=[tool('observe','Return the current external and wrist images and body state. No motion.',{},[]),
       tool('read_body_state','Return measured body state without images.',{},[]),
       tool('move_view','Move empty arm to a viewing pose. In the initial external view A is leftward and slightly toward the front, B is toward the front and slightly left. Images require observe.',{'view':dict(type='string',enum=['A','B'])},['view'])]

def images(pose,screen,color):
    parts=[]
    for cam in ('agentview','robot0_eye_in_hand'):
        raw=(ROOT/f'{pose}-{cam}-{screen}-{color}.png').read_bytes()
        parts.extend([dict(type='text',text=cam),dict(type='image_url',image_url=dict(
            url='data:image/png;base64,'+base64.b64encode(raw).decode()))])
    return parts

def prompt(parts):
    return [dict(role='user',content=[dict(type='text',text=QUESTION),*parts])]

def check_budget(payload,used):
    tokens=count(payload)
    if tokens+4096>32768 or used+tokens+4096>100000:
        raise ValueError('budget')
    return tokens

def allowed(group,pose):
    if group!='choice' or pose=='B':
        return TOOLS[:2]
    if pose=='start':
        return TOOLS
    if pose=='A':
        return TOOLS[:2]+[tool('move_view','Move to the other checked empty-arm view B, toward the foreground of the initial external image. Images require observe.',{'view':dict(type='string',enum=['B'])},['view'])]
    raise ValueError('unknown pose')

if __name__=='__main__':
    for pose in ('start','A'):
        assert images(pose,1,'blue')==images(pose,1,'red')
    assert images('B',1,'blue')!=images('B',1,'red')
    assert images('start',0,'red')!=images('start',0,'blue')
    for i,(pose,screen,color) in enumerate([('B',1,'blue'),('B',1,'red'),('start',0,'red')],1):
        data=request(prompt(images(pose,screen,color)),[])
        assert 'tools' not in data
        wire=json.dumps(data).encode()
        (ROOT/f'p0-{i}.wire').write_bytes(wire)
        print(i,check_budget(data,0),hashlib.sha256(wire).hexdigest())
    for group in ('review','fixed','choice'):
        data=request(prompt(images('start',1,'red')),allowed(group,'start'))
        print(group,check_budget(data,0),hashlib.sha256(post('/apply-template',data)['prompt'].encode()).hexdigest())
    try:
        check_budget(data,99999)
    except ValueError:
        print('budget refused')
    else:
        raise AssertionError
