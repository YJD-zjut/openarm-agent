"""R03-F: one local autonomous simulation. No evaluator channels in request."""
import json,sys,time
from r03e_place import TASK, pins, Body, trial, config
from r03f_motion import Feedback
from r01_a11_score import evaluate

OLD='At most 20 responses including final.'
RULE=('Up to 20 decision responses (tools or final). After decision 20, if needed and permitted, '
      'one report-only response with no actions. Time, physical and token limits also apply.')

def prepare(messages,stable):
    system=messages[0]['content']
    if system.count(OLD)!=1:raise ValueError('unexpected response protocol')
    head,mark,suffix=system.partition(' Historical dual view indices: ')
    if not mark:raise ValueError('missing history provenance')
    head=head.replace(OLD,RULE)
    meta=mark+suffix
    if stable:
        return [dict(messages[0],content=head),*messages[1:],dict(role='user',content=meta.strip())]
    return [dict(messages[0],content=head+meta),*messages[1:]]

class Agent(Feedback):
    stable=False
    def prepare_context(self,payload,spent):
        result=super().prepare_context(payload,spent)
        ms=prepare(result['messages'],self.stable)
        self.event('context_layout',stable=self.stable,report_only='tools' not in payload)
        return dict(result,messages=ms)

def main(scene,layout,kind):
    if kind not in ('hold','place') or layout not in ('head','tail'):raise ValueError('condition')
    label={'E02':'blue cube','E05':'yellow rectangular box'}[scene]
    task=TASK.replace('tall orange-red bottle with the light gray cap',label) if kind=='place' else f'Pick up the {label} and keep holding it.'
    pins()
    b=Body(config(scene))
    try:
        s=Agent(b,'conditional')
        try:
            s.stable=layout=='tail'
            trial(s,task,s.deadline)
            if kind=='hold' and not s.diagnostic and not s.unknown:
                evaluate(s,'K1',time.monotonic()+120)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':main(*sys.argv[1:])
