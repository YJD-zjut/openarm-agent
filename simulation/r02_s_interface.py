"""Real opt-in command/receipt diagnostic, including refusals with no dispatch."""
from r02_fixed import Body
from r02_s_session import Candidate,tools
from r02_root6_test import config
from r01_a11 import pins
import json

def main():
 pins();a=Body(config)
 try:
  s=Candidate(a,'S5')
  try:
   s.source='deterministic';s.event('offered_s_tools',tools=tools())
   def call(cid,name,args):
    r=s.actor(cid,name,args);print(json.dumps(dict(call=cid,name=name,result=r)),flush=True);return r
   first=dict(frame='world',xyz_m=[.032,-.058,.228],yaw_world_rad=0.)
   if call('prefix','move',first)['status']!='motion_completed':return
   second=dict(first,xyz_m=[.032,-.058,.278])
   if call('coarse','move',second)['status']!='motion_completed':return
   # A fresh explicit precision request using the same measured state/target.
   fine=dict(second,motion_criteria=dict(position_m=.001,rotation_rad=.045))
   r=call('fine','move',fine)
   if r['status'] not in ('motion_completed','partial'):return
   if call('satisfied','move',fine)['status']!='motion_completed':return
   for i,bad in enumerate([dict(position_m=0,rotation_rad=.045),dict(position_m=True,rotation_rad=.045)]):
    before=int(a.data['steps']);n=a.i
    assert call('bad'+str(i),'move',dict(second,motion_criteria=bad))['status']=='not_started'
    assert int(a.data['steps'])==before and a.i==n
   assert call('range','move',dict(first,xyz_m=[100.,0.,0.]))['status']=='not_started'
   if call('maintain','maintain_pose',dict(reference='last_target',steps=12))['status']!='motion_completed':return
   call('observe','observe',{})
  finally:s.close()
 finally:a.close()
if __name__=='__main__':main()
