"""Unprompted organization of E02/E05 transfers in new instances. No fixed prefix."""
import sys
from r03f_agent import Agent,config,pins,TASK,trial
from r03f_load_trial import Meter
from r03f_exit import Probe

CASES={'FS33':('E02','paced'),'FS34':('E02','probe'),
       'FS35':('E05','probe'),'FS36':('E05','paced')}

EXTENDED={'FS38':'FS33','FS39':'FS36'}
CASES.update({k:CASES[v] for k,v in EXTENDED.items()})

class Longer(Agent):
    decision_slots=26
    def prepare_context(self,payload,spent):
        from r03f_agent import RULE
        data=super().prepare_context(payload,spent)
        head=data['messages'][0]
        if head['content'].count(RULE)!=1 or RULE.count('20')!=2:
            raise ValueError('slot contract')
        head['content']=head['content'].replace(RULE,RULE.replace('20',str(self.decision_slots)))
        return data

FORMATTED={'FS41':'FS39','FS42':'FS38'}
CASES.update({k:CASES[v] for k,v in FORMATTED.items()})

class Formatted(Longer):
    def prepare_context(self,payload,spent):
        from r03f_wire_cost import compact_records
        return compact_records(super().prepare_context(payload,spent))

def main(tag):
    scene,mode=CASES[tag]
    label={'E02':'blue cube','E05':'yellow rectangular box'}[scene]
    task=TASK.replace('tall orange-red bottle with the light gray cap',label)
    if task==TASK:raise ValueError('unbound')
    pins()
    body={'paced':Meter,'probe':Probe}[mode](config(scene,paced=True))
    try:
        s=(Formatted if tag in FORMATTED else Longer if tag in EXTENDED else Agent)(body,'conditional')
        try:
            s.event('free_transfer_config',tag=tag,scene=scene,mode=mode,task=task)
            trial(s,task,s.deadline)
        finally:s.close()
    finally:body.close()

if __name__=='__main__':main(sys.argv[1])
