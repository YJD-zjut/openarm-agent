"""Finite offline receiver integration: no CAN socket, no ROS publisher."""
import argparse,json,time,sys,tempfile
from pathlib import Path
from left_can_receiver_process import Receiver,Watch
from mit_reviewed_speed_policy import ReviewedSpeedMonitor
ROOT=Path(__file__).resolve().parents[1]

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=ROOT/'results/mit_diagnosis_20261111/left_receiver_repair');a=ap.parse_args();out=a.output;out.mkdir(exist_ok=False);raw=ROOT/'logs/left_Y_once_20261111_01/raw_can.jsonl';w=Watch();first=None
 for line in raw.open():
  r=json.loads(line);w.feed(dict(r))
  if w.fault and first is None:first=w.fault
 assert first and first['joint']==4 and abs(first['current']['t']-3593.178774661)<1e-6 and first['decision']=='halt'
 # Recorded user-side gap remains a stop: new kernel timestamps do not waive it.
 recorded_first={'joint':first['joint'],'host_t':first['current']['t'],'reason':first['reason']}
 del w
 source=[json.loads(l) for l in (ROOT/'results/mit_diagnosis_20261111/left_dual_timestamps_01.jsonl').open()];origin=source[0]['host_monotonic_ns']/1e9;source=[r for r in source if r['host_monotonic_ns']/1e9-origin<4]
 fixture=out/'healthy_replay.jsonl';fixture.write_text(''.join(json.dumps(r)+'\n' for r in source));receiver=Receiver(out/'simulated_receiver',replay=fixture,replay_scale=.5);result={};deadline=time.monotonic()+15
 try:
  while True:
   try:s=receiver.snapshot()
   except RuntimeError as e:
    if receiver.process.poll() is not None or time.monotonic()>deadline:raise
    time.sleep(.01);continue
   if len(s['latest'])==14 and s['frames']>200:break
   time.sleep(.01)
  receiver.set_phase('initial_hold');before=receiver.snapshot()['frames'];start=time.monotonic()
  # Deliberately monopolize parent Python execution for 200ms.
  while time.monotonic()-start<.2:sum(i*i for i in range(300))
  s=receiver.snapshot();after=s['frames'];assert after-before>100,(before,after);assert s['fault'] is None,s['fault'];result.update(parent_busy_ms=(time.monotonic()-start)*1000,child_frames_during_parent_busy=after-before,child_fault_after_busy=s['fault'])
  while time.monotonic()<deadline:
   s=receiver.snapshot();assert s['fault'] is None,s['fault']
   if s['frames']==len(source):break
   time.sleep(.02)
  assert s['frames']==len(source)
 finally:receiver.close()
 outcome=json.loads((out/'simulated_receiver/receiver_outcome.json').read_text());assert outcome['normal_stop'] and outcome['simulation'] and outcome['CAN_sends']==0 and outcome['fault'] is None
 for failure in ['disabled','speed','gap','position']:
  monitor=ReviewedSpeedMonitor()
  for n in range(20):assert monitor.observe(1,100+n*.01,0,0,1,'test',n)['decision']!='halt'
  t=100.20;q=v=0.;state=1
  if failure=='disabled':state=0
  elif failure=='speed':v=.36
  elif failure=='gap':t=100.24
  else:q=.1
  assert monitor.observe(1,t,q,v,state,'test',20)['decision']=='halt'
 # Dead peer must fail, not silently return last cached state.
 try:receiver.snapshot()
 except (RuntimeError,OSError):pass
 else:raise AssertionError('Dead receiver accepted')
 result.update(passed=True,offline_only=True,CAN_sends=0,ROS_publishers=0,recorded_gap_still_halts=recorded_first,simulated_frames=outcome['frames'],fault_cases=['disabled','speed','gap','position','dead_receiver'],unchanged_monitor=True,live_validation_performed=False)
 (out/'validation.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
