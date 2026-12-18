"""EXP01-D1 alternate object, no historical lookup instruction."""
import time
from r03d_sense import Sense,Body,pins,trial
from r03d_task import SCENES,evaluate

if __name__=='__main__':
    pins()
    _,task,score=SCENES['D02']
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_paced'))
    try:
        s=Sense(b,'conditional')
        try:
            trial(s,task,s.deadline)
            if not s.diagnostic:evaluate(s,score,time.monotonic()+120)
        finally:s.close()
    finally:b.close()
