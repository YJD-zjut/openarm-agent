"""Isolated autonomous relocation. No reference poses or evaluator access."""
import time
from r03d_support_trial import Landing,Body,pins
from r03d_output import NamedOutput
from r03c import trial

TASK=('Move the tall orange-red bottle with the light gray cap at least 5 cm in the '
      'negative world X direction, lifting it clear of the table by more than 3 cm. '
      'Leave it standing unsupported by the hand on the tabletop, withdraw the hand '
      'and report the outcome and uncertainty.')

class Place(Landing,NamedOutput):
    @property
    def model_tools(self):
        tools=super().model_tools
        if self.diagnostic or self.readonly:
            return [t for t in tools if t['function']['name']!='lower_until_support']
        for t in tools:
            f=t['function']
            if f['name']=='gripper':
                f['description']='12 steps. Close and supported opening use feedback to the measured dispatch pose. Drift still possible. Check actual contact and displacement.'
            if f['name']=='lower_until_support':
                f['description']+=' Separate top-level call only. Ordinary carry forbids support recontact. Measured body state, not target attainment, determines the outcome.'
        return tools
    def prepare_motion(self,name,args,state):
        if name=='lower_until_support' and time.monotonic()+self.arm.wait_seconds>=self.deadline:
            raise ValueError('worker reservation')
        return super().prepare_motion(name,args,state)

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=Place(b,'conditional')
        try:trial(s,TASK,s.deadline)
        finally:s.close()
    finally:b.close()
