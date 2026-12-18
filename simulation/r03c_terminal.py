"""Opt-in reporting slot, no dispatch path and no extra physics."""
import json
from r03c_options import Options,Body,pins,autonomous
from r01_v2_agent import compact,count,usage,send_http,sha,remaining

def scoped(r):
    if r.get('status') in ('interrupted','partial','motion_completed') and 'execution' in r:
        if 'steps' in r:
            r=dict(r,step_scope={'session_total':r['steps'],'this_dispatch':r.get('actual_steps')})
    return r

class Reporter(Options):
    terminal_report=True
    def feedback(self,cid,result):
        return super().feedback(cid,scoped(result))
    def closeout(self,messages,spent,deadline):
        if self.unknown or self.log.inflight:raise RuntimeError('unconfirmed')
        last=next(m for m in reversed(messages) if m['role']=='assistant')
        ids=[c['id'] for c in last.get('tool_calls',[])]
        if not ids:raise RuntimeError('no terminal tool result')
        payload=self.prepare_context(dict(messages=messages),spent)
        ms=payload['messages']
        if [m['tool_call_id'] for m in ms if m['role']=='tool'][-len(ids):]!=ids:
            raise RuntimeError('missing terminal results')
        w=compact(dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,
            messages=ms+[dict(role='user',content='Reporting only. No tools or further actions. Report task status, evidence and uncertainty.')]))
        turn=getattr(self,'decision_slots',20)+1
        if any((self.arm.run/f'{turn}.{k}').exists() for k in ('wire','response')):
            raise RuntimeError('report slot already used')
        raw=json.dumps(w).encode()
        audit={}
        n=count(w,audit)
        self.event('preflight',turn=turn,wire=sha(raw),spent=spent,report_only=True,**audit)
        if not 0<n<=32768-4096 or spent+n+4096>self.trial_tokens:raise RuntimeError('token reservation')
        (self.arm.run/f'{turn}.wire').write_bytes(raw)
        status,b=send_http(raw,remaining(deadline))
        (self.arm.run/f'{turn}.response').write_bytes(b)
        out=json.loads(b)
        self.delivery(w,out)
        if out.get('usage'):
            spent+=usage(n,out)
            self.event('charge',turn=turn,spent=spent,status=status)
        remaining(deadline)
        if status!=200 or out.get('error') or not out.get('usage') or out.get('model')!='qwen4':
            raise RuntimeError('closeout response')
        c,=out['choices']
        m=c['message']
        t=m.get('content')
        if c['finish_reason']!='stop' or m.get('tool_calls') or m['role']!='assistant' or not isinstance(t,str) or not t.strip() or self.text_call(t):
            raise RuntimeError('no valid report')
        self.event('answer',turn=turn,text=t,report_only=True)
        return t
if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=3502,initial=0,r02_hand=True,r03=True,r02_family='root6'))
    try:
        s=Reporter(b,'conditional')
        try:autonomous(s)
        finally:s.close()
    finally:b.close()
