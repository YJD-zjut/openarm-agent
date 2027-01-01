"""Past-only, opt-in camera comparison from actual agent-visible evidence.

Only the first accepted global view for this instruction and an independently
bound, already present, later global view qualify. No scene/evaluator access.
"""
from base64 import b64decode
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json

from PIL import Image
from ._fast_rua.conversation import Conversation

CAM='agentview'
PREFIX='data:image/png;base64,'
TITLE='Active goal (same ID denotes continuation): '


@dataclass(frozen=True)
class Photo:
    goal: str
    snapshot: str
    state: str
    step: int
    camera: tuple
    raw: bytes

    def label(self):
        return dict(snapshot=self.snapshot,step=self.step,state=self.state,
                    png=sha256(self.raw).hexdigest())


class Frames:
    def __init__(self):
        self.goal=self.frame=self.anchor=None

    def record(self,kind,eid,data):
        if kind in ('research_followup','current_user_task'):
            # The initial observation is sampled before current_user_task.
            if self.goal or kind=='research_followup':
                self.frame=None
            self.goal=eid
            self.anchor=None
        elif kind=='sample':
            self.frame=data

    def find(self,wire):
        if not self.goal or not self.frame:
            return
        ms=wire.get('messages') or []
        if len(ms)<3 or ms[1].get('role')!='user':return
        header=ms[1].get('content')
        if not isinstance(header,str) or not header.startswith(TITLE):return
        if json.loads(header[len(TITLE):].splitlines()[0])['event_id']!=self.goal:return
        f=self.frame
        body=f['state']
        if body['status']!='confirmed' or body['locked']:return
        seen=[]
        for msg in ms:
            c=msg.get('content')
            if msg.get('role')!='user' or not isinstance(c,list) or len(c)<3:continue
            if (c[0].get('type')!='text' or not c[0].get('text','').startswith('{"snapshot":')
                or c[1].get('text')!=CAM or c[2].get('type')!='image_url'):continue
            header=json.loads(c[0]['text'])
            sid=header['snapshot']['snapshot_id']
            if sid!=f['snapshot_id']:continue
            data=header['body']
            if (header['snapshot']['state_id']!=body['id'] or
                    any(body[k]!=data.get(k) for k in ('steps','time','id','locked','status'))):
                return
            url=c[2]['image_url']['url']
            if not url.startswith(PREFIX):return
            raw=b64decode(url[len(PREFIX):],validate=True)
            h=f['hashes']
            with Image.open(BytesIO(raw)) as img:
                if (img.format!='PNG' or img.mode!='RGB' or img.size!=(384,384)
                        or sha256(img.tobytes()).hexdigest()!=h[CAM]):return
            seen.append(Photo(self.goal,sid,body['id'],body['steps'],
                              (h[CAM+'_T'],h[CAM+'_K'],img.size),raw))
        if len(seen)==1:return seen[0]

    def accepted(self,wire):
        if self.anchor is None:
            self.anchor=self.find(wire)

    def pair(self,wire,mode='pinned'):
        if mode not in ('pinned','repeat'):raise ValueError('comparison')
        old=self.anchor
        if old is None or self.goal!=old.goal:return wire,None
        new=self.find(wire)
        if (not new or new.step<=old.step or old.state==new.state or
            new.camera!=old.camera or new.snapshot==old.snapshot):
            return wire,None
        if old.raw==new.raw:return wire,None
        a=old if mode=='pinned' else new
        c=Conversation('')
        # No upstream trim() on the actual model history. This optional
        # presentation always leaves the original messages intact.
        pics=[c.picture(v.raw,f'{CAM}, recorded step {v.step}',pinned=(i==0),kind=CAM)
              for i,v in enumerate((a,new))]
        c.user('Image references for the active goal. Same camera. Repeated steps '
               'mean the same capture. These are historical, not new observations or action handles.',pics)
        note=c.wire()[-1]
        meta=dict(goal=self.goal,mode=mode,photos=[v.label() for v in (a,new)],
                  camera=old.camera[:2],image_bytes=c.live_counts()[1],
                  note_sha=sha256(json.dumps(note).encode()).hexdigest())
        return dict(wire,messages=[*wire['messages'],note]),meta


class PinObservation:
    def event(self,kind,**data):
        eid=super().event(kind,**data)
        if not hasattr(self,'_frames'):self._frames=Frames()
        self._frames.record(kind,eid,data)
        return eid

    def eligible(self):
        return (not (self.readonly or self.unknown or self.diagnostic or self.log.inflight)
                and self.active_task_event and self.active_task_event==self._frames.goal)

    def delivery(self,wire,response):
        super().delivery(wire,response)
        if (self.eligible() and response.get('choices') and not response.get('error')
                and not self._frames.anchor):
            try:
                self._frames.accepted(wire)
            except (TypeError,KeyError,ValueError,AttributeError,OSError,IndexError) as err:
                self.event('photo_pair_missing',reason=type(err).__name__)
            if self._frames.anchor:
                self.event('photo_anchor',task=self.active_task_event,photo=self._frames.anchor.label(),
                           source=sha256(json.dumps(wire).encode()).hexdigest())

    def prepare_context(self,payload,spent):
        wire=super().prepare_context(payload,spent)
        if not self.eligible():return wire
        try:
            expanded,meta=self._frames.pair(wire)
        except (TypeError,KeyError,ValueError,AttributeError,OSError,IndexError) as err:
            self.event('photo_pair_missing',reason=type(err).__name__)
            return wire
        if not meta:return wire
        from harness01.context import compact
        from r01_v2_count import count
        from r04b_window import room,SLACK,WINDOW
        n=count(dict(compact(expanded),max_tokens=4096))
        fits=n+4096+SLACK<=WINDOW
        self.event('photo_pair',view=meta,prompt=n,selected=fits)
        return dict(expanded,max_tokens=room(n)) if fits else wire
