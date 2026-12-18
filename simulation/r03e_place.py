"""E-S03/05. Reuse the D place interface with new scene and object."""
import sys
from r03d_place import Place,Body,pins,trial,TASK
from r03e_boxes import config

def run(scene):
    label={'E05':'yellow rectangular box','E02':'blue cube'}[scene]
    task=TASK.replace('tall orange-red bottle with the light gray cap',label)
    if task==TASK:raise ValueError('task')
    pins()
    b=Body(config(scene))
    try:
        s=Place(b,'conditional')
        try:trial(s,task,s.deadline)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':run(sys.argv[1])
