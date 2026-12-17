"""Post-hoc rigid wrist control, no trace, no joint state, no dispatch."""
from pathlib import Path
import json
import numpy as np
import mujoco as mj
from r01_b17 import compare

def check():
    out={}
    for prefix,t in [('fd49863a',4),('6a10197a',3),('5ea0ab19',3)]:
        p,=Path('runs').glob(prefix+'*')
        model=mj.MjModel.from_xml_path(str(p/'actual.xml'))
        call,=json.loads((p/f'{t}.response').read_text())['choices'][0]['message']['tool_calls']
        assert call['function']['name']=='move'
        with np.load(p/'1.npz',allow_pickle=False) as packet:
            cmd=json.loads(call['function']['arguments'])
            out[p.name]=compare(model,packet,cmd,rigid=True)
    return out

if __name__=='__main__':
    out=check()
    assert out==json.loads(Path('../../R01/b18/rigid.json').read_text())
    print('raw inputs reproduce all three rigid-wrist results')
