"""Finite unachievable-request diagnostic, one correction attempt and feedback."""
from r02_fixed import Body
from r02_root6_test import config
from r02_s_session import Candidate
from r01_a11 import pins
import json

def main():
 pins();a=Body(config)
 try:
  s=Candidate(a,'S5')
  try:
   s.source='deterministic'
   args=dict(frame='world',xyz_m=[.032,-.058,.228],yaw_world_rad=0)
   r=s.actor('prefix','move',args)
   if r['status']!='motion_completed':return
   r=s.actor('finite-request','move',dict(args,xyz_m=[.032,-.058,.278],motion_criteria=dict(position_m=1e-12,rotation_rad=.045)))
   print(json.dumps(dict(stage='request',reply=r)),flush=True)
   print(json.dumps(dict(stage='feedback',reply=s.actor('read','read_body_state',{}))),flush=True)
   if r['status']=='partial' and r.get('permission')=='new_check':
    # Explicitly choose the original coarse criterion. No repeated unattainable request.
    print(json.dumps(dict(stage='coarse',reply=s.actor('coarse','move',dict(args,xyz_m=[.032,-.058,.278])))),flush=True)
  finally:s.close()
 finally:a.close()
if __name__=='__main__':main()
