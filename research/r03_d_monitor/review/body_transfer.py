"""Run from repo root with simulation on PYTHONPATH, passing archived S04 folder."""
import json,sys,subprocess,hashlib,re
from pathlib import Path
from rua_perception.body_profile import panda_receipt,openarm_sample
from rua_perception.state import SelfWorld

def get(name):
    return subprocess.check_output(['git','show','0ffff05:simulation/r03c_data/'+name])

def main(folder):
    raw=re.sub(rb'@R02PNG([a-f0-9]{64})@',lambda m:get(m[1].decode()+'.b64'),get('D03/7.wire.refs'))
    assert hashlib.sha256(raw).hexdigest()==json.loads(get('D03/files.json'))['7.wire']
    receipt,=[json.loads(m['content']) for m in json.loads(raw)['messages']
              if m['role']=='tool' and '"eef"' in m['content']]
    world=SelfWorld()
    panda=panda_receipt(receipt)
    world.record_body(panda)
    op=json.loads((folder/'operations.json').read_text())[0]
    s=op['observation_before']
    original=json.loads((folder/(s+'.body.json')).read_text())
    arm=openarm_sample(original)
    assert arm['state_id']==s
    world.record_body(arm)
    for fn,row in [(panda_receipt,original),(openarm_sample,dict(measurement=panda))]:
        try:fn(row)
        except ValueError:pass
        else:raise AssertionError('cross-embodiment misbinding')
    try:world.project_translation(panda['state_id'],'tcp',[0,0,1])
    except ValueError as exc:assert str(exc)=='orientation_unknown'
    else:raise AssertionError('tool body rotation used as grip-site rotation')
    assert arm['gripper']['gap_m'] is None
    print(json.dumps([world.body(item['state_id']) for item in (panda,arm)],indent=2))

if __name__=='__main__':
    if not __debug__:raise SystemExit('requires assertions')
    main(Path(sys.argv[1]))
