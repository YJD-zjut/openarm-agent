"""FS47. No final answer or reference coordinates in the input."""
from r03f_free import BoundaryHistory,config,Meter,pins,TASK
from r03f_opportunity import replay,_trial_loop
from r03f_agent import RULE
from r03f_loaded import airborne
import json

class CarryWindow(BoundaryHistory):
    terminal_report=False
    def prepare_context(self,payload,spent):
        w=super().prepare_context(payload,self.prior_cost+spent)
        head=w['messages'][0]
        prior=RULE.replace('20','26')
        if head['content'].count(prior)!=1:raise ValueError('unexpected protocol')
        head['content']=head['content'].replace(prior,
            '26 decision responses are complete. Up to four additional responses with tools or a final answer remain. Time, physical and token limits also apply.')
        if not spent:
            msg,=[m for m in w['messages'] if m.get('tool_call_id')==self.final_receipt]
            if json.loads(msg['content'])['snapshot_id']!=self.snapshot['snapshot_id']:
                raise ValueError('wrong sample')
        return w

if __name__=='__main__':
    pins()
    b=Meter(config('E02',paced=True))
    try:
        s=CarryWindow(b,'conditional')
        try:
            replay(s,TASK.replace('tall orange-red bottle with the light gray cap','blue cube'),parent='FS46')
            airborne(s)
            try:_trial_loop(s,s.prior.copy(),s.deadline,None,iter(()),slots=4)
            except RuntimeError as exc:
                if str(exc)!='no final within budget':raise
                s.event('window_end',turns=4)
        finally:s.close()
    finally:b.close()
