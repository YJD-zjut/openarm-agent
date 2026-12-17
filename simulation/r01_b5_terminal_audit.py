"""Inspect archived terminal positions. Not a replacement for execution evaluation."""
import json
from pathlib import Path
import numpy as np
root=Path('../../R01');out={}
for group,index in [('A',2),('B',3)]:
 p=Path((root/('b5-attempt-'+group)).read_text().splitlines()[-1])
 packet=np.load(p/(str(index)+'.npz'),allow_pickle=False)
 rows=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()]
 terminal=rows[-1]
 cmd=[json.loads(x) for x in (p/'control/audit.jsonl').read_text().splitlines() if json.loads(x).get('cmd')][-1]['cmd']
 target=np.array(cmd['xyz']);obs=np.array(packet['eef']);end=np.array(terminal['tcp'])
 obs_err=float(np.linalg.norm(target-obs));end_err=float(np.linalg.norm(target-end))
 out[group]=dict(observation_error_mm=obs_err*1000,terminal_scan_error_mm=end_err*1000,observation_below_frozen_3mm=obs_err<.003,terminal_below_frozen_3mm=end_err<.003,orientation_and_stability='not assessed')
 assert obs_err<.003 and end_err<.003
print(json.dumps(out,indent=2))
