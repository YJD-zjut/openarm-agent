"""Scale an empty-hand OSC translation without rotating the intended displacement."""
import numpy as np


def directed_translation(delta, command):
    # Inherit active per-axis caps directly. No component may grow.
    delta=np.asarray(delta,dtype=float)
    cmd=np.asarray(command,dtype=float)
    if (delta.shape!=(3,) or cmd.shape!=(3,) or not np.isfinite(delta).all()
            or not np.isfinite(cmd).all() or np.any(cmd*delta<0)):
        raise ValueError('invalid direction')
    scale=np.max(np.abs(delta))
    if not scale:
        return np.zeros(3)
    return np.clip((delta/scale)*np.max(np.abs(cmd)),-np.abs(cmd),np.abs(cmd))
