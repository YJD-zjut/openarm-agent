"""Panda receives no task ID, position, colour mask, grade or command hint."""
import sys,time
from r03e_boxes import config
from r03d_context import session_type
from r03d_sense import Body,pins,trial
from r03d_task import evaluate

def run(mode,key):
    if mode not in ('capture','hold'):raise ValueError('mode')
    pins()
    b=Body(config(key))
    try:
        s=session_type()(b,'conditional')
        try:
            if mode=='capture':
                s.source='deterministic'
                print(s.capture()['snapshot_id'],flush=True)
            else:
                trial(s,'Pick up the yellow rectangular box and keep holding it.',s.deadline)
                if not s.diagnostic:evaluate(s,'01' if key=='E02' else 'K1',time.monotonic()+120)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(*sys.argv[1:])
