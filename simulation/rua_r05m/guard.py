"""Independent observation loop. Stale progress requests diagnosis, never cancellation."""
import argparse,json,time,urllib.request,urllib.error
from pathlib import Path

def diagnose_stale(request,alerts,active,state,age,threshold):
 key=(active,state['diagnostic']['last_observed_progress_ns'])
 if age<threshold or key in alerts:return None
 # A transport/diagnostic failure is not a completed diagnostic. Leave this
 # identity eligible for a later observation; never resubmit generation.
 diagnostic=request('/diagnose',dict(request_id=active))
 alerts.add(key)
 return diagnostic

def main():
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--service-pid',type=int,required=True);p.add_argument('--diagnostic-after-s',type=float,default=30);a=p.parse_args()
 root=Path(a.output);root.mkdir(parents=True,exist_ok=False)
 def request(path,body=None):
  req=urllib.request.Request('http://127.0.0.1:'+str(a.port)+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=5) as r:return json.load(r)
 def log(**row):
  with (root/'events.jsonl').open('a') as f:f.write(json.dumps(dict(wall_ns=time.time_ns(),**row))+'\n');f.flush()
 alerts=set();last_active=None;accepted_seen=None
 while Path(f'/proc/{a.service_pid}').exists():
  try:
   health=request('/');active=health['active']
   if active!=last_active:accepted_seen=time.monotonic();last_active=active
   log(heartbeat=True,health=health)
   if active:
    state=request('/requests/'+active)
    age=state['diagnostic']['progress_age_s']
    if age is None:age=time.monotonic()-accepted_seen
    diagnostic=diagnose_stale(request,alerts,active,state,age,a.diagnostic_after_s)
    if diagnostic is not None:
     log(alert='no recent worker progress',age_s=age,diagnostic=diagnostic,automatic_cancellation=False)
   if not health['alive']:break
  except Exception as exc:log(observation_error=type(exc).__name__,reason=str(exc))
  time.sleep(2)
 log(ended=True,reason='service or worker terminal')
if __name__=='__main__':main()
