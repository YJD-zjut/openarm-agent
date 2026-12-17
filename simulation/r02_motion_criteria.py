"""Isolated, explicit convergence requests. These are not safety or task scores."""
import math
from numbers import Real
import numpy as np
DEFAULT={'position_m':.003,'rotation_rad':.045}

def criteria(raw):
    if raw is None:return dict(DEFAULT)
    if not isinstance(raw,dict) or set(raw)!=set(DEFAULT):raise ValueError('motion_criteria_keys')
    if any(isinstance(x,bool) or not isinstance(x,Real) or not math.isfinite(x) or x<=0 for x in raw.values()):
        raise ValueError('motion_criteria_values')
    # No assertion of attainable precision. Existing finite segment and guards remain.
    return dict(raw)

def reached(delta,rotation,scope=None):
    c=criteria(getattr(scope,'motion_criteria',None))
    return bool(np.linalg.norm(delta)<c['position_m'] and np.linalg.norm(rotation)<c['rotation_rad'])
