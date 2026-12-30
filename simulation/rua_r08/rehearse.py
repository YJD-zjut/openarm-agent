"""Zero-generation input rehearsal on archived requests. No predictions of behavior."""
import sys,json
from pathlib import Path
from types import SimpleNamespace as NS
from rua_r08.retain import RetainGrid,historical
from rua_r08.verify_projection import audit
from rua_r06.reconcile import lines

class Logged:
    def event(self,kind,**data):
        if kind=='grid_projection':self.record.append(data)
        return self.event_id
    def delivery(self,*args):pass
    def prepare_context(self,payload,spent):return payload

class Deck(RetainGrid,Logged):
    readonly=unknown=False
    log=NS(inflight=False)

def play(p):
    src=audit(p)
    d=Deck()
    d.arm=NS(run=p)
    d.record=[]
    ready={}
    for e in lines(next(p.glob('?'*32+'.jsonl'))):
        k=e['kind']
        if k=='current_user_task':d.active_task_event=e['id']
        if k=='gallery_prepared':ready[e['call_id']]=e
        if k!='preflight':continue
        w=json.load(open(p/f"{e['turn']}.wire"))
        ids=[m['tool_call_id'] for m in w['messages'] if m.get('tool_call_id') in ready]
        imgs=list(filter(historical,w['messages']))
        if imgs:
            assert len(imgs)==len(ids)==1
            d.extra=imgs[0]
            item=ready.pop(ids[0])
            d.event_id=item['id']
            d.event(**item)
        out=d.prepare_context(w,0)
        if out is not w:
            assert out['messages'][0:1]+out['messages'][2:]==w['messages']
            assert out['messages'][1]==d._delivered[-1]
            return dict(root=p.name,turn=e['turn'],original=e['flat'],candidate=d.record[-1])
        d.delivery(w,json.load(open(p/f"{e['turn']}.response")))
    raise ValueError('no exposure')
if __name__=='__main__':print(json.dumps(play(Path(sys.argv[1])),indent=2))
