from collect18m import task,cases,run
import sys,json
from pathlib import Path
k=sys.argv[1]
num=2000+int(k[1:])
cases[k]=num,cases['P'][1],0
assert not Path('runs/QA18f',k).exists()
t=task('QA',k)
assert t.setup()[-1]==14
run(k,experiment=t)
