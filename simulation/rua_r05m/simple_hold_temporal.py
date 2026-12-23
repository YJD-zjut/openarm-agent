"""Original pre-answer held interval separated from postdecision passive sampling."""
import json,os
from pathlib import Path
import numpy as np

def main(root,post):
 p=Path(root);ev=json.loads((p/'events.json').read_bytes());window=json.loads((p/'window.json').read_bytes());layout=json.loads((p/'layout.json').read_bytes());c=json.loads((p/'contacts.json').read_bytes())
 with np.load(p/'physics.npz',allow_pickle=False) as a:t=a['time'];q=a['qpos']
 z=q[:,layout['block0']+2];rise=z-z[min(40,len(z)-1)];flags=[]
 for pairs,h in zip(c,rise):
  names={name for pair in pairs if 'block0' in pair for name in pair}
  flags.append('front_table' not in names and all('openarm_right_'+s+'_finger_collision' in names for s in ('left','right')) and h>.05)
 ix=np.flatnonzero(t<=ev['sim_s']+1e-9);tail=0
 for i in ix[::-1]:
  if not flags[i]:break
  tail+=1
 assert tail>=100 and ev['termination']=='stop' and len(t)-len(ix)==120
 releases=[json.loads(s) for s in (Path(post)/'release-results.jsonl').read_text().splitlines()]
 assert len(releases)==2 and all(not r['still_present'] for r in releases)
 out=dict(contributor='Monitor',run=p.name,agent_end_s=ev['sim_s'],sample_end_s=float(t[-1]),pre_answer_end_sample_s=float(t[ix[-1]]),pre_answer_bilateral_off_table_over50mm_tail_samples=tail,pre_answer_tail_duration_s=float(t[ix[-1]]-t[ix[-tail]]),pre_answer_rise_m=float(rise[ix[-1]]),all_sample_max_rise_m=float(rise.max()),postdecision_passive_samples=120,postdecision_passive_s=float(t[-1]-ev['sim_s']),software_termination=ev['termination'],model_requests=len(ev['requests']),resource_releases=releases,model_calls=0,physical_integrations=0,scope='Original native strict bilateral contacts/no table/>50mm trajectory criterion. Already192 samples before final answer, not inflated by120 passive postdecision samples. Simulator contacts/positions and visual evidence, not independent physical sensors or stable generalization. Original two partial engineering stops preserved; task success does not imply every explanation in final answer correct or training eligible.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('pre-answer192 samples/1.91s hold established independently of120 passive postdecision samples')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
