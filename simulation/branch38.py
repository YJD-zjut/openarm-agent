"""D038 simulation-only replay. No evaluator or learned policy."""
import sys,json,subprocess,os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from live35 import Cards,task,attach,run,put
import live35,bridge11
from route18j import Raised
class Joined(Raised):
    def path(self,key):
        x,q,up,via=super().path(key)
        if len(via)==2 and via[-1][2]>=self.data['eef'][2]:
            via=via[-1:]
            self.guard(via+[x+up,x,x+up])
        return x,q,up,via

def read(p):return json.loads(p.read_text())
def worker(argv,**kw):
    argv=list(argv)
    assert Path(argv[1]).name=='panda11.py'
    argv[1]=Path(argv[1]).with_name('long38.py')
    return subprocess.Popen(argv,**kw)
if __name__=='__main__':
    mode,src=sys.argv[1:]
    assert src in ['XACP','XRCP','XACG','XPFI'] and mode in ['L','M']
    d=Path('runs')/read(Path('runs')/(src+'18f')/'U3/run.json')['run']
    t=task(mode+src,'U3')
    setup=t.setup
    rounds=len(read(d/'events.json')['requests'])
    t.setup=lambda:(*setup()[:3],rounds)
    if mode=='M':t.sim_class=Joined
    c=Cards(t,'CA')
    attach(t,'deterministic')
    def replay(data,p,send):
        j=c.i
        a=read(d/f'{j}.native.json')
        a.pop('usage',None)
        return a
    live35.invoke=replay
    if mode=='L':
        with patch.object(bridge11,'subprocess',SimpleNamespace(Popen=worker,PIPE=subprocess.PIPE)):
            run('U3',experiment=t,model=c.model)
    else:run('U3',experiment=t,model=c.model)
