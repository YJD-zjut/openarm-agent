"""D10. Opt-in historical actuator feedback, never a current observation."""
from r03d_gap_trial import Gap,run
from r03d_handoff_check import compare

def evidence(rows):
    out=[]
    for tag,mode in [('D07-1','close'),('D08-1','last_target'),('D09','open'),('D07-2','close'),('D08-2','last_target')]:
        row=rows[tag]
        end=row['states'][1]
        out.append(dict(ref=tag,common_start='X' if row['prefix']==47 else 'Y',
                        arm_or_jaw_command=mode,steps=end['step']-row['prefix'],
                        tcp_drift_mm=round(end['tcp_drift_mm'],2),
                        actual_gap_mm=round(end['gap_mm'],2),
                        opposed_recent=end['opposed'],
                        interrupted_at_palm=bool(row['first'] and row['first']['part']=='palm')))
    return out

class Experience(Gap):
    @property
    def model_tools(self):
        tools=super().model_tools
        for t in tools:
            f=t['function']
            if f['name']=='closure_history':
                f['description']+=' Includes measured TCP drift with gripper and pose controls after approaches.'
        return tools

    def actor(self,cid,name,a):
        if name!='closure_history':
            return super().actor(cid,name,a)
        self._history_call=cid
        try:
            return super().actor(cid,name,a)
        finally:
            self._history_call=None

    def feedback(self,cid,result):
        if cid and cid==getattr(self,'_history_call',None) and result.get('historical') and 'records' in result and result.get('status')=='read' and 'scope' in result:
            result=dict(result,prior_transitions=evidence(compare()),
                        source_note='Panda isolated developer comparisons. Only the first command at each historical start is shown. X and Y are different moving states, neither identifies your state. No motion recommendation or guarantee.')
        return super().feedback(cid,result)

if __name__=='__main__':
    run('D03',agent=Experience)
