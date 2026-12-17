"""One fresh autonomous trial per old fixture, opt-in S01/S03 tools. No memory."""
import sys,time,json,urllib.request
from r02_fixed import Body
from r02_s_session import Candidate
from r01_a11 import pins,trial,TASK
from r01_a11_score import evaluate

def run(fixture):
 if fixture not in (3302,4102):raise ValueError
 meta=json.load(urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5))
 if not any(x['id']=='qwen4' and x['status']['value']=='loaded' and x['meta']['n_ctx']==32768 for x in meta['data']):raise RuntimeError('model identity')
 pins();a=Body(dict(fixture14=fixture,initial=0))
 try:
  s=Candidate(a,'S5')
  try:
   s.event('s04_autonomy',fixture=fixture,source='self',memory=None,old_comparison='not paired causal estimate',request_limit=20)
   trial(s,TASK['K1'],time.monotonic()+900)
   evaluate(s,'K1',time.monotonic()+120)
  finally:s.close()
 finally:a.close()
if __name__=='__main__':run(int(sys.argv[1]))
