"""Exit 3 for a fresh slot. Stop on partial or malformed records, never resample failures."""
import json,sys
from pathlib import Path
def status(slot):
 if not slot.exists():return 3
 run=json.loads((slot/'run.json').read_text())['run']
 assert len(run)==32 and all(c in '0123456789abcdef' for c in run)
 p=slot.parents[1]/run
 e=json.loads((p/'events.json').read_text())
 assert e['termination'] and e['wall_s']>0
 assert isinstance(json.loads((p/'history.json').read_text()),list)
 assert (p/'evaluation/trace.jsonl').stat().st_size
 for i in range(len(e['requests'])):
  for kind in ('request','response'):
   json.loads((p/f'{i}.{kind}.json').read_text())
 return 0
if __name__=='__main__':sys.exit(status(Path('runs',sys.argv[1]+'18f',sys.argv[2])))
