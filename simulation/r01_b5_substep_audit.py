"""Compare stored controller observation with actual recorded substep TCP."""
import json
from pathlib import Path
import numpy as np
root=Path('../../R01');out={}
for group,index in [('A',2),('B',3)]:
 p=Path((root/('b5-attempt-'+group)).read_text().splitlines()[-1])
 packet=np.load(p/(str(index)+'.npz'),allow_pickle=False)
 rows=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()]
 terminal=rows[-1];step=terminal['index'][0]
 same=[r for r in rows if r.get('action')=='move' and r.get('index',[None])[0]==step]
 nearest=min(same,key=lambda r:np.linalg.norm(np.array(r['tcp'])-packet['eef']))
 distance=float(np.linalg.norm(np.array(nearest['tcp'])-packet['eef']))
 assert distance<1e-12
 out[group]=dict(packet_time=float(packet['time']),matching_scan_time=nearest['time'],matching_index=nearest['index'],terminal_index=terminal['index'],position_match_m=distance,time_difference_s=float(packet['time'])-nearest['time'],terminal_error_mm=float(np.linalg.norm(np.array(terminal['tcp'])-packet['eef'])*1000))
print(json.dumps(out,indent=2))
