"""Read the published sensor packet only. No replayed model or dynamics."""
from pathlib import Path
import json
import numpy as np
from rua_e.moving import frame
from rua_perception.state import SelfWorld
from rua_r04.stream import Stream


def sample(p):
    mem=SelfWorld()
    entry,views=frame(mem,p.name,(p/'tap.npz').read_bytes(),list(map(json.loads,(p/'clock.jsonl').read_bytes().splitlines())))
    b=entry['state']
    if b['packet_sha256']!='0caeaa41f7e608bfa30618f5db21c63e0786418d4969feabd61d46cd2289e675':
        raise ValueError('different fixture')
    # Developer diagnostic seed, no target label: nearest chromatic pixel to centre.
    a=views['agentview']
    yy,xx=np.where((np.ptp(a.rgb,axis=2)>55)&a.view.valid)
    j=np.argmin((yy-a.rgb.shape[0]/2)**2+(xx-a.rgb.shape[1]/2)**2)
    stream=Stream(mem,'colour-1',a,[int(xx[j]),int(yy[j])],run=p.name)
    for obs in views.values():
        e=stream.ingest(obs,b['capture_ns'],replay=True)
        e.update(packet_sha256=b['packet_sha256'],source_publish_ns=e.pop('published_ns'),
                 published_ns=None,limitation=entry['limitation'])
        yield e


if __name__=='__main__':
    for event in sample(Path('r02_h_review/11871ad4ee2f47ea957915665a716703')):
        print(json.dumps(event,allow_nan=False))
