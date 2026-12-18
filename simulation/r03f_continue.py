"""New simulation sessions. Matched confirmed prefix, free suffix, no past reasoning."""
import sys,json
from r03f_agent import Agent,Body,pins,config,trial,TASK
from r03f_evidence import events,root
from r03e_prefix import issue
from r01_a11_score import read

GLOSS=(' Contact fields are scoped to the sampled body time. gap_m is a measured opening, '
       'not an open/close command. empty refers to the contact tracker. opposed_recent '
       'requires opposing finger contacts and recent relative position consistency. '
       'supported concerns contact of the tracked body with the table. These fields '
       'do not establish identity, load sharing, clearance or continued retention.')

class Defined(Agent):
    def prepare_context(self,payload,spent):
        out=super().prepare_context(payload,spent)
        m=out['messages'][0]
        out['messages'][0]=dict(m,content=m['content']+GLOSS)
        return out

def prefix(s):
    d=root/'FS09'
    history=events('FS09')
    a=read(d/'control/audit.jsonl')
    cmds=[x['cmd'] for x in history if x['kind']=='dispatch']
    if (history[-1]['kind']!='end' or history[-1]['unknown'] or history[-1]['locked']
        or len(cmds)!=5 or cmds!=[v['cmd'] for v in a[1:]]
        or any(v['error'] or v['errors'] or v['receipt']['status']!='segment_finished' for v in a)):
        raise ValueError('not confirmed')
    s.source='replay'
    for i,c in enumerate(cmds):
        if c==dict(grip=1):issue(s,'prefix'+str(i),'gripper',command='close')
        elif set(c)=={'xyz','quat','motion_criteria'} and c['quat']==[1.,0.,0.,6.123233995736766e-17]:
            issue(s,'prefix'+str(i),'move',frame='world',xyz_m=c['xyz'],yaw_world_rad=0.,motion_criteria=c['motion_criteria'])
        else:raise ValueError('not supported')
    path='evaluation/trace.jsonl'
    if (d/path).read_bytes()!=(s.arm.run/path).read_bytes():raise RuntimeError('unmatched')
    s.event('matched_prefix',parent='FS09',steps=s.current()['steps'])
    if s.actor('capture','observe',{})['status']!='read' or not s.snapshot:raise RuntimeError('capture')
    s.source='self'

def run(mode):
    pins()
    b=Body(config('E05'))
    try:
        if mode=='explained':
            from r03f_clearance import Explained
            s=Explained(b,'conditional')
        else:s={'plain':Agent,'defined':Defined}[mode](b,'conditional')
        try:
            prefix(s)
            task=TASK.replace('tall orange-red bottle with the light gray cap','yellow rectangular box')
            trial(s,task,s.deadline)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(sys.argv[1])
