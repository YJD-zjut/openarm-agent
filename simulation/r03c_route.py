"""One bend per mixed coordinate, current observed depth only."""
from pathlib import Path
import json,numpy as np,itertools
from r03_plan import predict
def routes(xml,p,cmd):
    x=p['eef']
    for bits in itertools.product((0,1),repeat=3):
        if sum(bits)==3:continue
        via=np.where(bits,cmd['xyz'],x).tolist() if any(bits) else None
        v=predict(xml,p,p['arm_q'],cmd,via=via)
        v.pop('joints')
        yield dict(v,via=via)
if __name__=='__main__':
    root=Path('r03c_data')
    results={}
    for tag in ('C18','C19'):
        d=Path(json.loads((root/'inventory.json').read_bytes())[tag]['root'])
        cmd=json.loads((root/(tag+'.json')).read_bytes())['commands'][-1]['cmd']
        with np.load(d/'0.npz') as p:
            results[tag]=list(routes(d/'actual.xml',p,cmd))
            for r in results[tag]:print(tag,r['via'],r['peak'],bool(r['end']))
    (root/'routes.json').write_text(json.dumps(results,indent=1))
