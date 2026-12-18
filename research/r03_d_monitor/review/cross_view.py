"""Offline selected fixture diagnostic. No object identities or hidden simulator state."""
from pathlib import Path
import json,sys
import numpy as np
from PIL import Image
from live_views import audit
from rua_perception.observation import Identity, Observation


def compare(folder):
    rows=audit(folder)
    results=[]
    for row in rows:
        if row['camera']!='d415' or not row['red_top_estimate']:
            continue
        sid=row['sid']
        packet=json.loads((folder/(sid+'.json')).read_text())
        views={}
        for name,item in packet['frames'].items():
            c=item['components']
            k=c['intrinsics']
            intr=np.array([[k['fx'],0,k['ppx']-.5],[0,k['fy'],k['ppy']-.5],[0,0,1.]])
            views[name]=Observation(Identity(sid,sid,name,row['time'],'base','saved RGB-D'),
                np.array(Image.open(folder/c['image'])),np.load(folder/c['depth_m']),intr,
                item['T_base_optical'],dict(state_id=sid,time_s=row['time']))
        xyz=row['red_top_estimate']['top']
        results.append(views['d435'].project_evidence(views['d415'],[xyz]))
    return results


if __name__=='__main__':
    print(json.dumps(compare(Path(sys.argv[1])),indent=2))
