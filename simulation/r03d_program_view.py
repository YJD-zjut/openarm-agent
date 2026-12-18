"""D26 autonomy within an explicit program-expression task. No target poses supplied."""
from r03d_output import NamedOutput,Body,pins,trial

TASK=('Use a workspace Python program of your own to move the open hand to a wrist '
      'viewpoint where you can inspect the tall orange-red bottle with a light gray cap. '
      'Choose the viewpoint and how to check your action. Do not touch objects. '
      'Individual tools and stopping remain available. Report what you can actually '
      'see in the resulting wrist image, where the bottle is in that image, and uncertainty.')

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=3302,initial=0,r02_hand=True,r03=True))
    try:
        s=NamedOutput(b,'conditional')
        try:trial(s,TASK,s.deadline)
        finally:s.close()
    finally:b.close()
