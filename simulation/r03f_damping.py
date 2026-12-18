"""Isolated hold only. Estimate free tracking drift from the configured OSC dynamics."""
import numpy as np

def corrected(controller,dt,velocity,base):
    a,b,_,_,scale=response(controller,dt,velocity)
    return np.clip(base-b*np.asarray(velocity)/(a*scale),-.53,.53)

def response(controller,dt,velocity):
    k=np.asarray(controller.kp)[:3]
    kd=np.asarray(controller.kd)[:3]
    scale=np.asarray(controller.output_max)[:3]
    v=np.asarray(velocity)
    if (not np.allclose(kd,2*np.sqrt(k)) or not np.all(k>0)
        or not np.allclose(controller.input_max,1) or not np.allclose(controller.input_min,-1)
        or not np.allclose(np.asarray(controller.output_min)[:3],-scale)
        or not np.all(scale>0) or not np.isfinite(dt) or dt<=0 or v.shape!=(3,) or not np.isfinite(v).all()):
        raise ValueError('unsupported OSC')
    # For p''=k(g-p)-2sqrt(k)p', end displacement = a*(g-p0)+b*v0.
    w=np.sqrt(k)
    b=dt*np.exp(-w*dt)
    a=1-(1+w*dt)*np.exp(-w*dt)
    return a,b,(1-w*dt)*np.exp(-w*dt),k*b,scale

def handoff(controller,dt,velocity,delta,left):
    """Two intervals of relative OSC setpoints, then remeasure to cancel terminal speed."""
    v=np.asarray(velocity)
    d=np.asarray(delta)
    if left not in (1,2) or d.shape!=(3,) or not np.isfinite(d).all():
        raise ValueError('unsupported interval')
    a,b,c,f,scale=response(controller,dt,v)
    if left==2:
        # dx=a*u+b*v, v_next=f*u+c*v. Eliminate u2 using v2=0.
        h=b-a*c/f
        u=(d-(b+h*c)*v)/(a+h*f)
    else:
        u=-c*v/f
    if not np.isfinite(u).all():raise ValueError('nonfinite')
    return np.clip(u/scale,-.53,.53)
