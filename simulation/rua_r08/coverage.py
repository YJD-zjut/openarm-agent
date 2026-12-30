"""Optional provenance on requested historical images. No extra frames or actions."""
from copy import deepcopy
import base64, hashlib
from rua_r08.retain import historical

def identity(e):
    return (e['run'],e['consumer'],e['camera'],e['grid']['image_sha256'],
            tuple((s['key'],s['evidence']) for s in e['sources']))

class Coverage:
    _offered=None
    def event(self,kind,**data):
        result=super().event(kind,**data)
        if kind in ('current_user_task','research_followup'):
            self._history_sent={}
            self._offered=None
        if kind=='gallery_prepared':
            key=identity(data)
            image=self.extra
            assert historical(image)
            assert hashlib.sha256(base64.b64decode(image['content'][1]['image_url']['url'].split(',')[1],validate=True)).hexdigest()==key[3]
            if key[0]!=self.arm.run.name or not key[1] or key[1]!=self.active_task_event:return result
            prev=getattr(self,'_history_sent',{}).get(key)
            if prev:
                image['content'][0]['text']+=(' Same recorded frames and pixels as an earlier delivered grid. '
                    'Reinspection is possible; this grid adds no new capture.')
            self._offered=key,data['call_id'],deepcopy(image)
            super().event('coverage_note',call_id=data['call_id'],previous=prev)
        return result

    def delivery(self,wire,out):
        result=super().delivery(wire,out)
        x,self._offered=self._offered,None
        if x and out.get('choices') and not out.get('error'):
            key,cid,m=x
            if (key[:2]==(self.arm.run.name,self.active_task_event) and m in wire['messages']
                and any(r.get('tool_call_id')==cid for r in wire['messages'])):
                if not hasattr(self,'_history_sent'):self._history_sent={}
                self._history_sent[key]=cid
        return result
