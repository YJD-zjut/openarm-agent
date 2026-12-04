#!/usr/bin/env python3
"""One bounded J4 read pair; no motion, restart or parameter writes."""
import argparse,json,subprocess,sys,time
from pathlib import Path
import numpy as np
from j4_terminal_test import ROOT,MANIFEST,driver,static,save
from test_cartesian_X5_shared_state import resume,latest,STATE,J4_STATE

def compare(before,after):
 result={}
 for rid in (80,81):
  b=next(x for x in before['samples'] if x['rid']==rid)
  a=next(x for x in after['samples'] if x['rid']==rid)
  result[str(rid)]={'before_raw_float':b['reply']['value'],'after_raw_float':a['reply']['value'],'delta_raw_float':a['reply']['value']-b['reply']['value']}
 return {'fields':result,'units_and_scale_unverified':True,'not_backlash_measurement':True}

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--read',action='store_true');ap.add_argument('--label',choices=['before','after']);ap.add_argument('--compare',nargs=2,type=Path);a=ap.parse_args()
 if a.compare:
  assert not a.read
  data=[json.loads((p/'registers/observer_outcome.json').read_text()) for p in a.compare]
  assert all(d['completed'] for d in data)
  print(json.dumps(compare(*data),indent=2));return
 assert a.read and a.label,'Use --read --label before/after or --compare DIR DIR'
 out=ROOT/'logs'/('j4_pair_'+a.label+'_'+time.strftime('%Y%m%d_%H%M%S'));out.mkdir(exist_ok=False);print('LOG_DIR='+str(out),flush=True)
 try:
  pid=driver();hold=static(pid,out,'prehold',3);wire,actual=latest(hold/'raw_can.jsonl')
  nominal,corr,filt,source=resume(wire,pid,[STATE,J4_STATE])
  assert np.max(abs(wire-actual))<.06,'Existing reference-error gate'
  save(out/'binding.json',dict(driver_pid=pid,wire_q=wire.tolist(),actual_q=actual.tolist(),nominal_q=nominal.tolist(),correction_q=corr.tolist(),filtered_velocity_q=filt.tolist(),source=source,no_motion=True))
  command=[sys.executable,str(ROOT/'scripts/encoder_static_handshake_v2.py'),'--execute','--joint','4','--manifest',str(MANIFEST),'--pid',str(pid),'--output-dir',str(out/'registers')]
  subprocess.run(command,check=True,cwd=ROOT)
  d=json.loads((out/'registers/observer_outcome.json').read_text());assert d['completed']
  s=d['samples'];values={str(x['rid']):x['reply']['value'] for x in s}
  save(out/'summary.json',dict(completed=True,driver_pid=pid,raw_float_values=values,serial_sample_separation_s=abs(s[1]['reply']['t']-s[0]['reply']['t']),units_and_scale_unverified=True,no_motion=True))
  print('J4_PAIR_READ_PASS '+json.dumps(values)+'；原保持参考未修改。',flush=True)
 except Exception as e:
  save(out/'error.json',{'error':str(e),'no_automatic_retry':True});raise
if __name__=='__main__':main()
