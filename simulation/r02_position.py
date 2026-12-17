"""Local task goal, not an action program. Keep the production motion gates."""
import time
from r02_fixed import Body
from r01_a11 import Local,trial,pins

def task(xyz):
    return ('Position your empty open gripper at world XYZ '+str(xyz)+
            ' metres, top-down yaw 0. Desired position error at most 2 mm and '
            'orientation error at most 0.045 rad. Avoid contact. Report whether '
            'the measured pose meets the task, or stop if uncertain.')

if __name__=='__main__':
    pins()
    arm=Body(dict(fixture14=4102,initial=0))
    try:
        session=Local(arm,'S5')
        try:
            trial(session,task([.076,-.09,.20]),time.monotonic()+900)
        finally:
            session.close()
    finally:
        arm.close()
