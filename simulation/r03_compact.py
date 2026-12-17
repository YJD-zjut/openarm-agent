from r03_agent import *
from r03_context import shrink
import subprocess
class Compact(Workspace):
    def prepare_context(self,payload,spent):
        self.history=copy.deepcopy(payload['messages'])
        if spent<80000:return payload
        messages=shrink(self.history)
        self.event('context_checkpoint',spent=spent,source_turns=len(self.history),retained=len(messages))
        return dict(payload,messages=messages)
    @property
    def model_tools(self):
        return super().model_tools+[tool('recall','Read one previous text message from this session by historical index. Images require observation.',dict(index=dict(type='integer')),['index'])]
    def actor(self,cid,name,a):
        if name!='recall':
            r=super().actor(cid,name,a)
            if r['status']=='motion_completed' and not getattr(self,'reconciled',False):
                self.reconciled=True
                packet=dict(ledger=self.log.file.name,live=self.current(),execution=r['execution'])
                result=subprocess.check_output([sys.executable,'r03_restart.py'],input=json.dumps(packet).encode(),timeout=10)
                self.event('reader_restart',result=json.loads(result))
            return r
        if self.unknown or cid in self.seen or self.log.inflight:raise RuntimeError('invalid read')
        self.seen.add(cid)
        i=a.get('index')
        self.log.decide(self.log.obs,self.source,dict(name=name,args=a,call_id=cid,state_id=self.current()['id']))
        if type(i)!=int or i<2 or i>=len(self.history) or self.history[i]['role'] not in ('assistant','tool'):
            return self.feedback(cid,dict(status='not_started',reason='invalid text reference'))
        m=self.history[i]
        return self.feedback(cid,dict(status='read',historical=True,record={k:m[k] for k in ('role','tool_calls','content') if k in m}))
if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True))
    try:
        s=Compact(b,'S5')
        s.variant='plan';s.plans={}
        try:
            trial(s,TASK['K1'],time.monotonic()+900)
            evaluate(s,'K1',time.monotonic()+120)
        finally:s.close()
    finally:b.close()
