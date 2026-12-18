"""Isolated hold only. Estimate free tracking drift from the configured OSC dynamics."""
import numpy as np

def corrected(controller,dt,velocity,base):
    k=np.asarray(controller.kp)[:3]
    kd=np.asarray(controller.kd)[:3]
    scale=np.asarray(controller.output_max)[:3]
    v=np.asarray(velocity)
    if (not np.allclose(kd,2*np.sqrt(k)) or not np.all(k>0)
        or not np.allclose(controller.input_max,1) or not np.allclose(controller.input_min,-1)
        or not np.allclose(np.asarray(controller.output_min)[:3],-scale)
        or not np.all(scale>0) or dt<=0 or v.shape!=(3,) or not np.isfinite(v).all()):
        raise ValueError('unsupported OSC')
    # For p''=k(g-p)-2sqrt(k)p', end displacement = a*(g-p0)+b*v0.
    w=np.sqrt(k)
    b=dt*np.exp(-w*dt)
    a=1-(1+w*dt)*np.exp(-w*dt)
    return np.clip(base-b*v/(a*scale),-.53,.53)
