"""OFFLINE prototype only. One nominal-trajectory clock; no ROS, CAN, or control-state writes."""
from dataclasses import dataclass
import numpy as np

@dataclass
class Motion:
 start:float
 end:float
 q0:np.ndarray
 q1:np.ndarray
 governed:bool=True

class QuinticReference:
 def __init__(self,initial,motions,end):self.initial=np.array(initial);self.motions=motions;self.end=end
 def sample(self,t):
  previous=self.initial
  for m in self.motions:
   if t<m.start:return previous.copy(),np.zeros(7),np.zeros(7)
   if t<m.end:
    s=np.clip((t-m.start)/(m.end-m.start),0,1);h=m.end-m.start;delta=m.q1-m.q0
    return m.q0+(10*s**3-15*s**4+6*s**5)*delta,(30*s*s-60*s**3+30*s**4)*delta/h,(60*s-180*s*s+120*s**3)*delta/h**2
   previous=m.q1
  return previous.copy(),np.zeros(7),np.zeros(7)
 def active(self,t):
  for i,m in enumerate(self.motions):
   if m.start<=t<m.end and m.governed:return i,m
  return None,None

class OriginalLinearReference(QuinticReference):
 """Old log compatibility only: preserve its original C0 sampled interpolator.
 Velocity has existing knot jumps; this is NOT a C1 hardware-ready reference.
 """
 def __init__(self,times,positions,motions,end):
  super().__init__(positions[0],motions,end);self.times=np.asarray(times);self.positions=np.asarray(positions)
 def sample(self,t):
  if t>=self.times[-1]:return self.positions[-1].copy(),np.zeros(7),np.zeros(7)
  i=max(0,int(np.searchsorted(self.times,t,side='right')-1));h=self.times[i+1]-self.times[i];v=(self.positions[i+1]-self.positions[i])/h
  return self.positions[i]+v*(t-self.times[i]),v,np.zeros(7)

class SharedClock:
 """Incremental measured-vs-nominal lag; signed initial static bias cancels.
 The existing position integral and velocity filter must still use REAL dt.
 """
 def __init__(self,reference,lever_provider,minimum=.35,smooth_seconds=.6,onset_mm=1.,full_mm=2.):
  assert 0<minimum<1 and smooth_seconds>0 and 0<onset_mm<full_mm
  self.ref=reference;self.lever_provider=lever_provider;self.minimum=minimum;self.smooth=smooth_seconds;self.low=onset_mm;self.high=full_mm;self.tau=0.;self.rate=1.;self.phase=None;self.origin=None;self.wire_origin=None;self.levers=None
 def step(self,actual,wire,dt):
  actual=np.asarray(actual);wire=np.asarray(wire);assert actual.shape==wire.shape==(7,) and np.isfinite(actual).all() and np.isfinite(wire).all() and 0<dt<=.06
  index,motion=self.ref.active(self.tau);q,_,_=self.ref.sample(self.tau);requested=1.;score=0.;progress=np.full(7,np.nan);nom_progress=np.nan;eligible=np.zeros(7,dtype=bool)
  if motion is not None:
   if self.phase!=index:
    self.phase=index;self.origin=actual.copy();self.wire_origin=wire.copy();self.levers=np.asarray(self.lever_provider(actual));assert self.levers.shape==(7,) and np.all(self.levers>=0)
   delta=motion.q1-motion.q0;eligible=abs(delta)>=np.radians(.1);direction=np.sign(delta)
   # Compare increments, never absolute q_command-q_actual. No moving baseline update.
   nominal_inc=q-motion.q0;actual_inc=actual-self.origin;nominal_lag=direction*(nominal_inc-actual_inc)
   wire_lag=direction*((wire-self.wire_origin)-actual_inc)
   # Require BOTH nominal-progress lag and new lag behind actual sent commands.
   # This avoids blindly forcing nominal IK joints when DLS deliberately redistributes them.
   lag=np.minimum(np.maximum(0.,nominal_lag),np.maximum(0.,wire_lag))
   # Two encoder codes are observation uncertainty, not a motor recalibration.
   impact=self.levers*np.maximum(0.,lag-2*25/65535)*1000
   if np.any(eligible):score=float(np.max(impact[eligible]));progress[eligible]=actual_inc[eligible]/delta[eligible];nom_progress=float(np.median(nominal_inc[eligible]/delta[eligible]))
   x=np.clip((score-self.low)/(self.high-self.low),0,1);requested=1-(1-self.minimum)*(x*x*(3-2*x))
  else:self.phase=None
  old_rate=self.rate;self.rate+=(1-np.exp(-dt/self.smooth))*(requested-self.rate);increment=.5*(old_rate+self.rate)*dt
  self.tau=min(self.ref.end,self.tau+increment)
  return {'tau':self.tau,'rate':self.rate,'requested':float(requested),'impact_mm':score,'nominal_progress':nom_progress,'measured_progress':progress,'eligible':eligible,'phase':index,'alpha_dot_estimate':(self.rate-old_rate)/dt}
