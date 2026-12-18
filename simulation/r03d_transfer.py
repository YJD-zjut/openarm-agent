"""New initial states, no changes to actuator, tools or evaluator."""
import sys,time
from r03d_layout import config
from r03d_experience import Experience
from r03c import Body,pins,TASK,trial,evaluate

if __name__=='__main__':
    pins()
    arm=Body(config(int(sys.argv[1])))
    try:
        s=Experience(arm,'conditional')
        try:
            trial(s,TASK['K1'],s.deadline)
            if not s.diagnostic:evaluate(s,'K1',time.monotonic()+120)
        finally:s.close()
    finally:arm.close()
