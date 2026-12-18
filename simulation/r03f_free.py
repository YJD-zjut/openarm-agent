"""Unprompted organization of E02/E05 transfers in new instances. No fixed prefix."""
import sys
from r03f_agent import Agent,config,pins,TASK,trial
from r03f_load_trial import Meter
from r03f_exit import Probe

CASES={'FS33':('E02','paced'),'FS34':('E02','probe'),
       'FS35':('E05','probe'),'FS36':('E05','paced')}

def main(tag):
    scene,mode=CASES[tag]
    label={'E02':'blue cube','E05':'yellow rectangular box'}[scene]
    task=TASK.replace('tall orange-red bottle with the light gray cap',label)
    if task==TASK:raise ValueError('unbound')
    pins()
    body={'paced':Meter,'probe':Probe}[mode](config(scene,paced=True))
    try:
        s=Agent(body,'conditional')
        try:
            s.event('free_transfer_config',tag=tag,scene=scene,mode=mode,task=task)
            trial(s,task,s.deadline)
        finally:s.close()
    finally:body.close()

if __name__=='__main__':main(sys.argv[1])
