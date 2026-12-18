"""Isolated EXP01. Task text and evaluator binding are separate from motion."""
import sys,time
from r03d_context import session_type
from r03c import Body,pins,trial,evaluate,TASK

SCENES={
    'D02':(3302,'Pick up the short dark brown bottle with the reddish-brown cap and keep holding it.','01'),
    'D03':(4102,TASK['K1'],'K1'),
}

def run(tag,agent=None):
    scene,task,score=SCENES[tag]
    pins()
    if agent is None:agent=session_type()
    b=Body(dict(fixture14=scene,initial=0,r02_hand=True,r03=True))
    try:
        s=agent(b,'conditional')
        try:
            trial(s,task,s.deadline)
            if not s.diagnostic:evaluate(s,score,time.monotonic()+120)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':run(sys.argv[1])
