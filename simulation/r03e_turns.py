"""E-S01: report actual remaining opportunities without altering dispatch."""
import sys,time
from r03d_experience import Experience
from r03d_layout import config
from r03d_task import SCENES,Body,pins,trial,evaluate

def describe(messages,turn):
    if not 1<=turn<=20:raise ValueError('turn')
    old='At most 20 responses including final.'
    text=messages[0]['content']
    if text.count(old)!=1:raise ValueError('prompt revision')
    new=('Tool-capable turn %d of 20 (%d more after this). You may finish now. '
         'After the last tool result only a report may be possible. Time, token and execution checks still apply.')%(turn,20-turn)
    return [dict(messages[0],content=text.replace(old,new)),*messages[1:]]

class Aware(Experience):
    def prepare_context(self,payload,spent):
        turn=1+sum(m['role']=='assistant' for m in payload['messages'])
        w=super().prepare_context(payload,spent)
        if 'tools' in payload:
            w=dict(w,messages=describe(w['messages'],turn))
        return w

if __name__=='__main__':
    cls={'E01':Experience,'E02':Aware}[sys.argv[1]]
    pins()
    _,task,score=SCENES['D02']
    b=Body(config(5100))
    try:
        s=cls(b,'conditional')
        try:
            trial(s,task,s.deadline)
            if not s.diagnostic:evaluate(s,score,time.monotonic()+120)
        finally:s.close()
    finally:b.close()
