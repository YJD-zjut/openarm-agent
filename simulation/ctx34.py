from harness01.context import compact,count,invoke
from pathlib import Path
import json,sys
def audit(root):
 for k in ['U','K','J7','J8']:
    p=root/json.loads((root/'HA18f'/k/'run.json').read_text())['run']
    for i,r in enumerate(json.loads((p/'events.json').read_text())['requests']):
        x=json.loads((p/f'{i}.request.json').read_text())
        a=count(x);b=count(compact(x))
        expected=r['usage']['prompt_tokens'] if r['usage'] else 31632
        print(k,i,a,b,expected,flush=True)
        assert a==expected and b<=a
if __name__=='__main__':
 if sys.argv[1]=='audit':audit(Path(sys.argv[2]))
 else:
    from liveha import task,run
    from agent import local
    from harness01.live import attach
    k=sys.argv[1];t=task('HB',k);attach(t)
    run(k,experiment=t,model=lambda d:invoke(d,t.sim.run,local))
