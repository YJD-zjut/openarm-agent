"""H1 compatibility probe. Only observation and state read capabilities exist here."""
from pathlib import Path
from hashlib import sha256
import json
from harness01.ledger import Episode
from backend import Sim
from bridge11 import Arm, CAMS
import sys


def probe(body):
    if body=='panda':
        s=Arm(dict(initial=0,fixture14=1903))
        snapshot,current,cameras=s.observe,s.state,CAMS
    elif body=='openarm':
        s=Sim(dict(seed=3))
        snapshot,current,cameras=s.get_robot_snapshot,s.get_robot_state,('d415','d435')
    else:
        raise ValueError("simulation only")
    try:
        ep=Episode(s.run,body=body,policy="deterministic",capability="read_state_v1",episode=s.run.name)
        for i in range(2):
            state=snapshot()
            files={k:sha256((s.run/(state['snapshot_id']+k+'.png')).read_bytes()).hexdigest() for k in cameras}
            o=ep.observe(state['snapshot_id'],files,state.get('steps'))
            d=ep.decide(o,'deterministic','get_robot_state')
            x=ep.begin(d,state['operation_number'])
            receipt=dict(current(),status='read')
            assert receipt['sim_time']==state['sim_time']
            t=ep.finish(x,receipt)
            (s.run/f'{i}.json').write_text(json.dumps(dict(state=state,receipt=receipt)))
            print(body,o,d,x,t,flush=True)
        ep.file.close()
    finally:
        s.close()


if __name__=='__main__':probe(sys.argv[1])
