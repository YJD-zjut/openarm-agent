"""Historical encoder inputs only. No execution privilege, point labels or images."""
import json
import time
from pathlib import Path
from .area import envelope
from .openarm_audit import digest


def read(p):
    return json.loads(p.read_bytes())


def inspect(tag):
    src=Path(__file__).parent/('OF'+tag)
    record=read(src/'report.json')
    assert not record['controller_isolated']
    folder=Path('runs')/record['run']
    hashes={k:h for h,k in (v.split('  ',1) for v in (src/'originals.sha256').read_text().splitlines())}
    def fetch(name):
        path=folder/name
        assert digest(path)==hashes[str(path)]
        return read(path)
    event=next(c for c in fetch('events.json')['calls'] if c['tool']=='place_on_support'
               and c['result'].get('placement_geometry'))
    v=event['result']
    op=fetch('operations.json')[v['operation_number']-1]
    assert op['attempt_id']==v['attempt_id'] and not op['partial']
    q=op['actual_before']['joint_state']['position'][9:17]
    g=dict(v['placement_geometry'])
    if tag=='042':
        h=next(x for x in fetch('stages.json') if x['label']=='close')['plane_reference']['estimated_offset_m']
        g['high_low_tcp_z'][1]+=h-(g['height_parameter_m']-.01055)
        g['height_parameter_m']=max(.05,h)
    start=time.monotonic()
    r=envelope(q,g)
    return dict(tag=tag,hand_reference='desk' if tag=='042' else 'recorded',q=q,
                attempt=op['attempt_id'],turn=event['i'],result=r,s=time.monotonic()-start)


if __name__=='__main__':
    print(json.dumps([inspect(i) for i in ('041','042','057')],indent=1,allow_nan=False))
