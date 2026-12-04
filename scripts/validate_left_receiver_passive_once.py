"""One finite passive full-monitor integration; no ROS publishers or CAN sends."""
import json,time,argparse
from pathlib import Path
from left_can_receiver_process import Receiver
KP=[540,540,495,475,108,163,108];KD=[2293,2129,1638,1474,655,573,491]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();assert not a.output.exists();a.output.mkdir()
 root=Path(__file__).resolve().parents[1];review=root/'results/mit_diagnosis_20261111/left_receiver_repair';assert json.loads((review/'final_integration/validation.json').read_text())['passed'];assert json.loads((review/'publisher_validation.json').read_text())['passed']
 r=Receiver(a.output/'receiver');report={'CAN_sends':0,'ROS_publishers':0,'passive_only':True,'passed':False};samples=[];error=None
 try:
  deadline=time.monotonic()+10
  while True:
   try:s=r.snapshot()
   except RuntimeError:
    if time.monotonic()>deadline or r.process.poll() is not None:raise
    time.sleep(.02);continue
   if len(s['latest'])==14:break
   if time.monotonic()>deadline:raise RuntimeError('Receiver startup timeout')
   time.sleep(.02)
  start=time.monotonic();references=None
  while time.monotonic()-start<20:
   s=r.snapshot();assert s['fault'] is None,s['fault'];now=time.monotonic();qs=[];refs=[]
   for j in range(1,8):
    tb,b=s['latest'][f'actual_{j}'];tc,c=s['latest'][f'command_{j}'];assert now-tb<.1 and now-tc<.1 and b['state']==1
    assert [c['kp_code'],c['kd_code'],c['v_code'],c['ff_code']]==[KP[j-1],KD[j-1],2047,2047];qs.append(b['q']);refs.append(c['q'])
   if references is None:references=refs
   assert references==refs,'Reference changed during passive integration'
   samples.append({'t':now,'q':qs,'ref':refs,'frames':s['frames']});time.sleep(.02)
  report.update(passed=True,duration_sec=time.monotonic()-start,checks=len(samples),reference=references)
 except Exception as e:error=repr(e);report['error']=error
 finally:
  r.close();child=json.loads((a.output/'receiver/receiver_outcome.json').read_text());report['receiver']=child
  if child['fault'] is not None or child['error'] is not None:report['passed']=False
  (a.output/'checks.json').write_text(json.dumps(samples));(a.output/'result.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='receiver'},indent=2));print(json.dumps({'receiver_frames':child['frames'],'receiver_fault':child['fault'],'receiver_error':child['error']}))
 if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
