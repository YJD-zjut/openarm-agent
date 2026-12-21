"""Independent after-run check only. No caller on the policy or control path."""
import base64,gzip,hashlib,io,json,sys
from pathlib import Path
import numpy as np
from PIL import Image
from r03f_evidence import root,events
from r04a_signal_audit import inspect


def check(tag):
    trial=inspect(tag)
    d=root/tag
    log=events(tag)
    samples={e['snapshot_id']:e for e in log if e['kind']=='sample'}
    states={round(s['time']*20):s for s in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if s['terminal']}
    calibration=json.loads((Path(__file__).parent/'r04a_checks/camera151.json').read_bytes())
    frames=[]
    for sid,delivery in trial['delivered'].items():
        s=samples[sid]
        step=delivery['step']
        assert s['state']['steps']==step
        arrays=[]
        for camera,key in zip(('agentview','robot0_eye_in_hand'),delivery['images'],strict=True):
            assert key.startswith('@R02PNG') and key.endswith('@')
            data=(root/(key[7:-1]+'.b64')).read_bytes()
            assert hashlib.sha256(data).hexdigest()==key[7:-1]
            rgb=np.asarray(Image.open(io.BytesIO(base64.b64decode(data,validate=True))))
            assert hashlib.sha256(rgb.tobytes()).hexdigest()==s['hashes'][camera]
            arrays.append(rgb)
        for key,v in calibration.items():
            assert hashlib.sha256(np.asarray(v).tobytes()).hexdigest()==s['hashes'][key]
        centre=states[step]['objects']['21']['xyz']
        uv=np.array(calibration['agentview_K'])@(np.linalg.inv(calibration['agentview_T'])@np.r_[centre,1])[:3]
        assert uv[2]>0
        x,y=np.rint(uv[:2]/uv[2]).astype(int)
        assert 0<=y<arrays[0].shape[0] and 0<=x<arrays[0].shape[1]
        frames.append(dict(pixel=[int(x),int(y)],step=step,turn=delivery['turns'][0],snapshot=sid,
            signal_centre=states[step]['objects']['21']['xyz'],
            agentview_rgb=arrays[0][y,x].tolist()))
    return dict(tag=tag,initial=trial['images'],frames=frames)


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    traces=[check(t) for t in sys.argv[1:]]
    assert all(t['initial']==traces[0]['initial'] for t in traces)
    print(json.dumps(traces,indent=2))
