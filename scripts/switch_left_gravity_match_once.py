"""One authorized fixed-reference FF switch via existing effort interfaces."""
import argparse,json,time,sys,inspect
from pathlib import Path
import numpy as np,PyKDL as kdl
import rclpy
from rcl_interfaces.srv import SetParameters
from rcl_interfaces.msg import Parameter,ParameterValue,ParameterType
from controller_manager_msgs.srv import SwitchController,ListControllers
from left_can_receiver_process import Receiver
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from calibration.homing_hardware import make_gravity_chain
from controllers.serial_chain_kinematics import SerialChainKinematics
KP=[540,540,495,475,108,163,108];KD=[2293,2129,1638,1474,655,573,491];CAPS=[6,6,3.5,3.5,2,1.5,1.5]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--execute',action='store_true');ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();assert a.execute and not a.output.exists();a.output.mkdir()
 rclpy.init();node=rclpy.create_node('left_gravity_match_switch_once');kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','left');ns={};exec(inspect.getsource(make_gravity_chain).replace('openarm_right_hand','openarm_left_hand'),dict(make_gravity_chain.__globals__),ns);chain=ns['make_gravity_chain'](ROOT/'generated/v10_bimanual_stock_gravity.urdf');dyn=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81))
 def call(typ,name,req):
  c=node.create_client(typ,name);assert c.wait_for_service(timeout_sec=3),name;f=c.call_async(req);rclpy.spin_until_future_complete(node,f,timeout_sec=3);assert f.done() and f.result() is not None;return f.result()
 def param(name,value):
  q=SetParameters.Request();q.parameters=[Parameter(name=name,value=ParameterValue(type=ParameterType.PARAMETER_BOOL,bool_value=value))];z=call(SetParameters,'/left_gravity_match_node/set_parameters',q);assert len(z.results)==1 and z.results[0].successful,str(z)
 receiver=Receiver(a.output/'receiver');log=[];report={'completed':False,'position_commands_sent':0,'hardware_restarted':False,'error':None};anchor=None
 def check(zero=False):
  nonlocal anchor
  s=receiver.snapshot();assert s['fault'] is None,s['fault'];now=time.monotonic();q=[];ref=[];ff=[]
  for j in range(1,8):
   tf,b=s['latest'][f'actual_{j}'];tc,c=s['latest'][f'command_{j}'];assert now-tf<.1 and now-tc<.1 and b['state']==1
   assert [c['kp_code'],c['kd_code'],c['v_code']]==[KP[j-1],KD[j-1],2047];assert not zero or c['ff_code']==2047
   assert abs(c['ff'])<=CAPS[j-1]+2*(54 if j<=2 else 28 if j<=4 else 10)/4095
   q.append(b['q']);ref.append(c['q']);ff.append(c['ff'])
  if anchor is None:anchor=ref
  assert anchor==ref,'Position reference changed';assert kin.within_limits(q);assert max(abs(np.array(ref)-q))<.06,'Reference error'
  item={'t':now,'phase':s['window_phase'],'q':q,'ref':ref,'ff':ff};log.append(item);return item
 try:
  until=time.monotonic()+10
  while True:
   try:s=receiver.snapshot()
   except RuntimeError:
    if time.monotonic()>until or receiver.process.poll() is not None:raise
    time.sleep(.02);continue
   if len(s['latest'])==14:break
   time.sleep(.02);assert time.monotonic()<until
  check(True)
  states=call(ListControllers,'/controller_manager/list_controllers',ListControllers.Request());states={c.name:c.state for c in states.controller};assert states['left_forward_position_controller']=='active' and states['left_gravity_effort_controller']=='inactive'
  req=SwitchController.Request();req.activate_controllers=['left_gravity_effort_controller'];req.strictness=2;assert call(SwitchController,'/controller_manager/switch_controller',req).ok
  begin=time.monotonic()
  while time.monotonic()-begin<3:check(True);time.sleep(.02)
  report['baseline_q']=np.mean([r['q'] for r in log],axis=0).tolist();report['fixed_reference']=anchor
  receiver.set_phase('initial_hold');param('enabled',True);report['enabled_request_ack_t']=time.monotonic();begin=time.monotonic()
  while time.monotonic()-begin<2:check();time.sleep(.02)
  receiver.set_phase('final_hold');begin=time.monotonic()
  while time.monotonic()-begin<12:check();time.sleep(.02)
  s=receiver.snapshot();assert len(s['windows'])==7 and all(b['span']<.003 and b['duration']>9.8 for b in s['windows'].values()),'Holding drift'
  receiver.set_phase('independent_hold');begin=time.monotonic()
  while time.monotonic()-begin<10:check();time.sleep(.02)
  s=receiver.snapshot();assert all(b['span']<.003 and b['duration']>9.8 for b in s['windows'].values()),'Independent hold drift'
  end=log[-1]['t'];tail=[r for r in log if r['t']>=end-10];qmean=np.mean([r['q'] for r in tail],axis=0);ffmean=np.mean([r['ff'] for r in tail],axis=0);qa,tau=kdl.JntArray(7),kdl.JntArray(7)
  for j in range(7):qa[j]=qmean[j]
  assert dyn.JntToGravity(qa,tau)>=0;expected=np.clip([tau[j]*.75 for j in range(7)],-np.array(CAPS),CAPS);lsb=np.array([108,108,56,56,20,20,20])/4095;assert np.all(abs(ffmean-expected)<2*lsb),'Wire FF/model mismatch'
  report.update(completed=True,final_q=qmean.tolist(),wire_ff_mean_sdk=ffmean.tolist(),expected_ff_sdk=expected.tolist(),before_error_deg=np.degrees(np.array(anchor)-report['baseline_q']).tolist(),after_error_deg=np.degrees(np.array(anchor)-qmean).tolist(),original_KP_KD_vref_preserved=True,reference_preserved=True,new_gravity_enabled_retained=True)
 except Exception as e:
  report['error']=repr(e)
  try:param('freeze',True);report['FF_frozen']=True
  except Exception as e:report['freeze_error']=repr(e)
  # No automatic rollback or second candidate; retain last FF and position reference.
 finally:
  receiver.close();(a.output/'checks.json').write_text(json.dumps(log));report['receiver']=json.loads((a.output/'receiver/receiver_outcome.json').read_text());(a.output/'outcome.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='receiver'},indent=2));node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
