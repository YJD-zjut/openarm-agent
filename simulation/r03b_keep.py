"""T13.6 keep recently retrieved evidence available; optional T13.5 read only."""
import json,sys,copy
from pathlib import Path
from r03b import Bound,tool,autonomous,run

def effects():
    out=[]
    for key,seq in [('base4102',64),('read4102',111)]:
        p,=(Path('r02_evidence/E')/key).glob('?'*32+'.jsonl')
        ref=p.stem+'/'+str(seq)
        r,=[e['result'] for e in map(json.loads,p.read_text().splitlines())
            if e.get('kind')=='receipt' and e['result'].get('execution')==ref]
        out.append(dict(execution=ref,status=r['status'],reason=r['reason'],
                        gap_m=r['body']['gap_m'],contact_checks=r['body']['contact_checks']))
    return out

def retained(history):
    found={}
    for i in range(len(history)-1,1,-1):
        m=history[i]
        if m['role']!='tool':continue
        r=json.loads(m['content'])
        if not r.get('historical') or 'record' not in r:continue
        record=r['record']
        if record.get('role')!='tool':continue
        body=json.loads(record['content'])
        if body.get('historical'):continue
        found.setdefault(record['content'],dict(retrieval=i,body=body))
        if len(found)==2:break
    return list(found.values())

class Kept(Bound):
    @property
    def model_tools(self):
        tools=super().model_tools
        if not self.diagnostic and self.variant in ('raw','conditional'):
            tools.append(tool('closure_history','Optional contrasting Panda jaw closure records. Historical, self-reviewed only; no reusable pose.',{},[]))
        return tools
    def prepare_context(self,payload,spent):
        out=super().prepare_context(payload,spent)
        msgs=out['messages']
        if getattr(self,'project',spent>=40000):
            records=retained(self.history)
            if records:msgs[2]['content']+=' Recent historical reads (not live): '+json.dumps(records)
        return out
    def actor(self,cid,name,a):
        if name=='closure_history' and not self.diagnostic and self.variant in ('raw','conditional'):
            if not cid or cid in self.seen or self.log.inflight or self.unknown:raise RuntimeError('invalid read')
            self.seen.add(cid)
            self.log.decide(self.log.obs,self.source,dict(name=name,call_id=cid,args=a,state_id=self.current()['id']))
            if a:return self.feedback(cid,dict(status='not_started',reason='unexpected arguments'))
            try:
                records=effects()
            except (OSError,ValueError,KeyError,TypeError) as exc:
                return self.feedback(cid,dict(status='not_started',dispatched=False,
                    reason='historical closure evidence unavailable or invalid',
                    history_error=type(exc).__name__,historical=True))
            r=dict(status='read',historical=True,records=records)
            if self.variant=='conditional':
                r['scope']='Both preceding approach segments completed. This did not establish clearance during jaw closure. Gap alone does not prove retention. Placement and approach may differ.'
            return self.feedback(cid,r)
        r=super().actor(cid,name,a)
        if name=='recall' and r.get('status')=='read':
            i=a['index']
            if i+1<len(self.history) and self.history[i]['role']=='tool':
                m=self.history[i+1]
                if m['role']=='user' and isinstance(m.get('content'),list) and len(m['content'])==1 and m['content'][0]['type']=='image_url':
                    self.extra=copy.deepcopy(m)
                    self.extra['content'].insert(0,dict(type='text',text='Historical detail paired with record '+str(i)))
        return r
if __name__=='__main__':run(autonomous,4102,sys.argv[1],Kept)
