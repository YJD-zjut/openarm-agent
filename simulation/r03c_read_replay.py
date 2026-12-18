"""Replay real sensors without instantiating any motion backend."""
from types import SimpleNamespace as NS
from pathlib import Path
import json,hashlib,time,numpy as np
from r01_a11 import point
from r03c import program
root=Path('r03c_data/C25')
src=Path(json.loads((root.parent/'inventory.json').read_bytes())['C25']['root'])
def restore(i,name):
    a=json.loads(json.loads((root/f'{i}.response').read_bytes())['choices'][0]['message']['tool_calls'][-1]['function']['arguments'])
    raw=src/name
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==json.loads((root/'files.json').read_bytes())[name]
    data=dict(np.load(raw))
    w=json.loads((root/f'{i}.wire.refs').read_bytes())
    obs=[json.loads(m['content'][0]['text']) for m in w['messages'] if isinstance(m['content'],list) and m['content'][0].get('text','').startswith('{"snapshot"')][-1]
    assert obs['body']['steps']==int(data['steps']) and obs['body']['time']==float(data['time'])
    s=NS(snapshot=obs['snapshot'],current=lambda:obs['body'],window46=True,arm=NS(data=data))
    def read(k,params):
        if k=='surface_point':return point(s,params)
        if k=='hand_geometry' and params=={}:return dict(status='read',hand=json.loads(str(data['hand'])),gap_m=obs['body']['gap_m'])
        raise ValueError(k)
    return program(a['code'],{},read,time.monotonic()+10)
if __name__=='__main__':
    print(json.dumps([restore(9,'4.npz'),restore(20,'12.npz')],indent=1))
