"""Expression positive control, not a free grasp trial."""
from r03d_gap_trial import Gap
from r03c import Body,pins,trial

TASK=('Use the workspace Python tool to obtain a different wrist viewpoint for inspecting '
      'the short dark brown bottle with the reddish-brown cap. Choose the viewpoint yourself. '
      'Do not touch objects. Report what the new wrist view shows and any uncertainty. '
      'Individual tools and stopping are available throughout.')

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True))
    try:
        s=Gap(b,'conditional')
        try:trial(s,TASK,s.deadline)
        finally:s.close()
    finally:b.close()
