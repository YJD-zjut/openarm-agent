import json
import sys
from pathlib import Path
import numpy as np

root=Path(sys.argv[1])
a,b=[[json.loads(s) for s in (root/i/"states.jsonl").read_text().splitlines()] for i in ("1","2")]
assert len(a)==len(b)==227
delta=np.abs(np.array([r["state"] for r in a])-np.array([r["state"] for r in b]))
print("server repeated state peak",delta.max(),"different steps",int((delta.max(axis=1)>0).sum()))
for rows in (a,b):
    first=next((r["step"] for r in rows if r["peak"]>1e-6),None)
    peak=max(rows,key=lambda r:r["peak"])["step"]
    print("first >1e-6",first,"peak step",peak)
    for r in rows:
        if any(t and abs(r["step"]-t)<=2 for t in [first,peak]):
            print(r["step"],r["peak"],r["component"],"gripper command",r["command"][-1],
                  "z command",r["command"][2],"contacts",r["contacts"])
