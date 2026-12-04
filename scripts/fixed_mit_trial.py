"""Pure sampling of a frozen fixed trajectory; no IK, ROS or CAN I/O."""
from bisect import bisect_right
import math
import numpy as np


def sample_reference(trajectory,elapsed):
    if not math.isfinite(elapsed) or elapsed<0:raise ValueError('Invalid reference time')
    rows=trajectory['samples'];period=trajectory['period_sec']
    # The frozen grid is uniform; clamp to the exact endpoint, never solve IK again.
    index=min(int(elapsed/period+1e-8),len(rows)-1)
    current=rows[index]
    if index==len(rows)-1:return np.asarray(current['q']),current['phase']
    following=rows[index+1]
    weight=max(0.,min(1.,(elapsed-current['t'])/(following['t']-current['t'])))
    return np.asarray(current['q'])+weight*(np.asarray(following['q'])-current['q']),current['phase']
