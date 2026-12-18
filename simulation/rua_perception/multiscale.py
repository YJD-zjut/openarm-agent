"""Render at a requested sampling density without advancing simulation or granting control."""
import numpy as np
from rua_perception.observation import Observation,Identity


def scaled_K(intr,width,height):
    # Pixel-centre indices, consistent with MetricView's half-pixel convention.
    x=width/intr['width']
    y=height/intr['height']
    if not np.isclose(x,y) or x<=0:
        raise ValueError('camera_aspect')
    return np.array([[x*intr['fx'],0,x*intr['ppx']-.5],
                     [0,y*intr['fy'],y*intr['ppy']-.5],[0,0,1.]])


def render(model,data,renderer,name,body,frame,source):
    from vision import capture, K
    import hashlib
    rgb,z,T=capture(model,data,renderer,name)
    intr=scaled_K(K[name],rgb.shape[1],rgb.shape[0])
    digest=hashlib.sha256()
    for part in (body['state_id'].encode(),name.encode(),intr.tobytes(),T.tobytes(),rgb.tobytes(),z.tobytes()):
        digest.update(part)
    identity=Identity(digest.hexdigest(),body['state_id'],name,float(data.time),frame,source)
    return Observation(identity,rgb,z,intr,T,body)
