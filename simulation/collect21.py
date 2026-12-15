from collect18m import task,cases,run
import sys
from pathlib import Path
k,mode=sys.argv[1:]
assert mode in ('QA','QB')
cases[k]=2000+int(k[1:]),cases[k[0]][1],0
assert not Path('runs',mode+'18f',k).exists()
t=task(mode,k)
assert t.setup()[-1]==14
run(k,experiment=t,effort='low' if mode=='QA' else 'none')
