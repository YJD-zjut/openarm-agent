"""Read-only F211 measurement check. Online module never receives this report."""
import json
from pathlib import Path
import numpy as np
from general09 import patches
from rua_r08m.effects import read
from .drift_probe import frame,TIMES
from .target_track import SurfaceServo
from .upstream.steering import SteeringChannel


def measure(name):
    ref=read(Path('runs/r08-jobs/R08OF211')/(name+'.json'))
    path=Path('runs',ref['run'])
    out=[]
    for i,sid in enumerate(ref['ids']):
        f,t=frame(path,sid)
        if not i:
            obs=patches(f,'d415',members=(members:=[]))
            tracker=SurfaceServo(f,sid,0,obs[0],members[0],SteeringChannel())
        row=tracker.observe(f,sid,t)
        out.append(row)
        if tracker.channel.has_pending():
            break
    return out


def report():
    refs=read(Path('rua_r08f/F211/report.json'))['passive']
    result={name:measure(name) for name in refs}
    for name,rows in result.items():
        for row,x in zip(rows,refs[name]['tracking']):
            assert x['evidence_id']==row['evidence_id'] and x['sim_s']==row['sim_s']
            if 'measured_mm' in row:
                row['measurement_error_mm']=float(np.linalg.norm(np.subtract(row['measured_mm'],x['actual_mm'])))
    return result


if __name__=='__main__':
    print(json.dumps(report(),indent=1,allow_nan=False))
