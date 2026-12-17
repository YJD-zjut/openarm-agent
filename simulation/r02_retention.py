"""Same-family abstention and historical regression. No source memory exposure."""
import sys,time
from r02_joint import Body,Local,Path,Conditions,config,pins,trial,lineage
from r01_a11 import TASK
from r01_a11_score import evaluate

def run(fixture):
    if fixture not in (3302,4102): raise ValueError
    pins()
    family=lineage(Path('runs/cross14'),fixture)['family']
    assert family==lineage(Path('runs/cross14'),4102)['family']
    body=Body(dict(fixture14=fixture,initial=0))
    try:
        s=Local(body,'S5')
        try:
            trial(s,TASK['K1'],time.monotonic()+900,core_request=dict(
                session=s.log.id,arm='E3',family=family,conditions=Conditions('Panda.sim','OSC','world'),
                memory=Path('r02_evidence/frozen_e1.json').read_bytes(),
                memory_sha256='0e58756d1a9c2ee8ee05cfd4a4b40206d08c42e2730eac9000d76fef8fee4a29'))
            evaluate(s,'K1',time.monotonic()+120)
        finally:
            s.close()
    finally:
        body.close()
if __name__=='__main__':
    run(int(sys.argv[1]))
