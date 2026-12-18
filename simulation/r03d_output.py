"""Program expression only. No inference from saved names to motion authority."""
from r03d_gap_trial import Gap
from r03d_workspace import TASK
from r03c import Body,pins,trial

class NamedOutput(Gap):
    output_alias=True

    @property
    def model_tools(self):
        tools=super().model_tools
        for t in tools:
            f=t['function']
            if f['name']=='workspace':
                f['description']+=' If result is never assigned in the source, out is its alias. The key names stored data only. A preview returns its own ref, distinct from this key.'
            if f['name']=='inspect_plan':
                f['description']+=' Use the exact ref from preview_move. A workspace key is not a plan ref.'
        return tools

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True))
    try:
        s=NamedOutput(b,'conditional')
        try:trial(s,TASK,s.deadline)
        finally:s.close()
    finally:b.close()
