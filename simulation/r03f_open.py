"""FS55. Isolated simulation only. Same task and action authority as FS46."""
from r03f_free import Meter,config,pins,TASK,trial
from r03f_agent import Agent,RULE
from r03f_wire_cost import compact_records
from r03f_history_effect import keep,from_history
from r03f_evidence import root

OPEN='You may use tools or give your final answer at any decision. Physical execution limits apply.'

class OpenTrial(Agent):
    open_simulation=True
    decision_slots=None
    trial_tokens=None
    terminal_report=False

    def prepare_context(self,payload,spent):
        w=super().prepare_context(payload,spent)
        h=w['messages'][0]
        if h['content'].count(RULE)!=1 or not w.get('tools'):
            raise ValueError('unexpected input')
        h['content']=h['content'].replace(RULE,OPEN)
        if getattr(self,'g2',False):
            h['content']=h['content'].replace('Return one tool call','Return a single action or batch independent same-frame reads').replace(' After final report the evaluator may independently advance 0.25 s with unchanged jaw target and zero OSC increments.','')
        return keep(compact_records(w),from_history(payload['messages']))

def main():
    if (root/'FS55').exists():raise ValueError('already archived')
    pins()
    b=Meter(config('E02',paced=True))
    try:
        s=OpenTrial(b,'conditional')
        s.deadline=float('inf')  # request and worker timeouts stay finite
        task=TASK.replace('tall orange-red bottle with the light gray cap','blue cube')
        try:
            s.event('free_transfer_config',tag='FS55',scene='E02',mode='paced',task=task,
                    decision_cap=None,cumulative_token_cap=None,session_seconds=None)
            trial(s,task,s.deadline)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':main()
