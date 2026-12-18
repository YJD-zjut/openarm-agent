"""Verify ES08's nested capture envelope against Monitor frame and original wire."""
import hashlib,json
from pathlib import Path
from rua_e.moving import frame,SelfWorld
from r03e_duplex import packet,np

def verify(tag):
    archive=Path('r03c_data')/tag
    raw=Path('runs')/json.loads(archive.with_suffix('.json').read_bytes())['id']
    manifest=json.loads((archive/'files.json').read_bytes())
    def read(name):
        b=(raw/name).read_bytes()
        assert hashlib.sha256(b).hexdigest()==manifest[name]
        return b
    data=read('tap.npz')
    ticks=list(map(json.loads,read('clock.jsonl').splitlines()))
    wire=json.loads(read('1.wire'))
    rec,_=frame(SelfWorld(),raw.name,data,ticks)
    with np.load(raw/'tap.npz') as tap:
        assert wire['messages'][-1]==packet(tap)
    state=rec['state']
    payload=json.loads(wire['messages'][-1]['content'][0]['text'])
    assert payload['current_at_decision']=='unknown'
    assert payload['jaw']==state['finger_slides_m']
    for k in ('time_s','tcp_m','velocity_m_s','body_id','frame','quat_xyzw'):
        assert payload['at_capture'][k]==state['tool_body_quat_xyzw' if k=='quat_xyzw' else k]
    i=next(j for j,r in enumerate(ticks) if r['kind']=='sample' and r['step']==16)
    for altered in [ticks[:i]+ticks[i+1:],ticks+[ticks[i]],ticks[:i]+[dict(ticks[i],eef=[0]*3)]+ticks[i+1:]]:
        try:frame(SelfWorld(),raw.name,data,altered)
        except ValueError:continue
        raise AssertionError('bad frame accepted')
    return dict(source=rec,negative_controls=3,request=manifest['1.wire'])

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps({t:verify(t) for t in ('ES08-D1','ES08-D2')},indent=2))
