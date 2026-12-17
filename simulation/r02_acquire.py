"""New isolated own-experience session. No memory read, no teacher."""
import time
from r02_fixed import Body
from r01_a11 import Local,trial,pins,TASK
from r01_a11_score import evaluate

if __name__=='__main__':
    pins()
    arm=Body(dict(fixture14=4102,initial=0))
    try:
        session=Local(arm,'S5')
        try:
            trial(session,TASK['K1'],time.monotonic()+900)
            evaluate(session,'K1',time.monotonic()+120)
        finally:
            session.close()
    finally:
        arm.close()
