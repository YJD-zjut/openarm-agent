"""Optional replay of one previously delivered, requested historical grid. No new read."""
from copy import deepcopy
from hashlib import sha256
from base64 import b64decode

def budget(w):
    from harness01.context import compact
    from r01_v2_count import count
    from r04b_window import WINDOW, SLACK, room
    n=count(dict(compact(w),max_tokens=4096))
    return n,room(n) if n+4096+SLACK<=WINDOW else None

def historical(m):
    c=m.get('content')
    return (m['role']=='user' and isinstance(c,list) and len(c)==2 and
            c[0].get('text','').startswith('Historical ') and ' thumbnails,' in c[0]['text']
            and 'No current snapshot or motion authority.' in c[0]['text']
            and c[1]['type']=='image_url')

class RetainGrid:
    _pending=None
    _delivered=None

    def event(self,kind,**data):
        result=super().event(kind,**data)
        if kind=='gallery_prepared':
            m=deepcopy(self.extra)
            assert historical(m)
            raw=b64decode(m['content'][1]['image_url']['url'].split(',')[1],validate=True)
            assert sha256(raw).hexdigest()==data['grid']['image_sha256']
            self._pending=(data['run'],data['consumer'],data['call_id'],m)
        elif kind in ('current_user_task','research_followup'):
            self._pending=self._delivered=None
        return result

    def delivery(self,wire,out):
        result=super().delivery(wire,out)
        pending,self._pending=self._pending,None
        if (pending and out.get('choices') and not out.get('error') and
                pending[-1] in wire['messages']):
            self._delivered=pending
        return result

    def prepare_context(self,payload,spent):
        w=super().prepare_context(payload,spent)
        saved=self._delivered
        if not saved or self._pending or self.readonly or self.unknown or self.log.inflight:
            return w
        run,goal,cid,m=saved
        ms=w['messages']
        if (not goal or goal!=self.active_task_event or run!=self.arm.run.name or
                ms[0]['role']!='system' or any(historical(x) for x in ms)):
            return w
        # Preserve every message, sequence and tool pair. Keep latest observations last.
        projected=dict(w,messages=[ms[0],m,*ms[1:]])
        n,limit=budget(projected)
        self.event('grid_projection',consumer=goal,run=run,call_id=cid,
                   prompt_if_used=n,selected=limit is not None)
        return w if limit is None else dict(projected,max_tokens=limit)
