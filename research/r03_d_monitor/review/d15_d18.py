"""Independent D15-D18 ledger/trace checks on extracted fixed source archives.
Does not claim complete evaluator replay when simulation run folders are absent."""
import gzip,json,math,sys
from pathlib import Path

def check(root):
 out={}
 for tag in ('D15','D16','D17','D18'):
  p=root/'r03c_data'/tag
  rows=[json.loads(x) for x in gzip.open(p/'a11.jsonl.gz','rt')]
  trace=(p/'evaluation/trace.jsonl').read_text().splitlines()
  cmds=[json.loads(x) for x in (p/'control/audit.jsonl').read_text().splitlines()]
  first=next((r for r in rows if r.get('error')),None)
  start=next(r for r in rows if r['terminal'])
  xyz=lambda r:r['objects']['19']['xyz']
  tail=[r for r in rows if r['time']>=rows[-1]['time']-.6]
  out[tag]=dict(a11=len(rows),trace=len(trace),control=len(cmds),
    first_error=None if first is None else {'index':first['index'],'error':first['error']},
    final_status=cmds[-1]['receipt']['status'],
    displacement_mm=[1000*(a-b) for a,b in zip(xyz(rows[-1]),xyz(start))],
    other_max_mm=max(math.dist(start['objects']['21']['xyz'],r['objects']['21']['xyz'])*1000
                     for r in rows if r['time']>=start['time']))
  if tag=='D18':
   out[tag].update(tail_samples=len(tail),
      support_all=all(set(r['objects']['19']['links'])=={1} for r in tail),
      released_all=all(not r['fingers'] for r in tail),
      last_dx_m=max(xyz(r)[0]-xyz(start)[0] for r in tail),
      peak_dz_m=max(xyz(r)[2]-xyz(start)[2] for r in rows))
 return out

if __name__=='__main__':
 print(json.dumps(check(Path(sys.argv[1])),indent=2))
