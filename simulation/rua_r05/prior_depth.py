"""Two observed frames, one proposed path. Never merge old points into current occupancy."""
from time import perf_counter
import numpy as np
from scipy.spatial import cKDTree
from r03_plan import Static, hand_sampler, visible_clouds


def packet(data):
    keys = ['arm_q', 'jaw'] + [c+k for c in ('agentview','robot0_eye_in_hand')
                               for k in ('','_z','_K','_T')]
    return {k:data[k].copy() for k in keys}


def identical(a,b):
    # Compare every source field, not the step number or just the camera name.
    return a.keys()==b.keys() and all(a[k].dtype==b[k].dtype and
        np.array_equal(a[k],b[k]) for k in a)


def compare(xml, prior, current, joints):
    s = Static(xml)
    q = s.d.qpos.copy()
    q[:9] = np.r_[prior['arm_q'],prior['jaw']]
    s.reset(q)
    points = np.vstack(list(visible_clouds(s, prior).values()))
    if not len(points):
        return dict(status='no earlier visible points')
    # Filter robot at capture time; evaluate the proposed path with today's jaw.
    q[:9] = np.r_[current['arm_q'],current['jaw']]
    s.reset(q)
    sample = hand_sampler(s, cKDTree(points))
    rows = [sample(j) for j in joints]
    return dict(peak={k:max(r[k] for r in rows) for k in ('palm','finger')},
                first_palm_sample=next((i for i,r in enumerate(rows) if r['palm']),None),
                scope='Previous distinct depth input only along this same proposed path. Objects may have moved. Counts depend on view. Zero does not imply clearance.')


class PriorDepth:
    def capture(self):
        result = super().capture()
        latest = getattr(self,'_latest',None)
        current = packet(self.arm.data)
        self._repeat = latest is not None and identical(latest[2],current)
        if not self._repeat:
            self._previous = latest
        self._latest = (result['snapshot_id'],result['body']['steps'],current)
        return result

    def predict_path(self,xml,p,q,goal):
        out = super().predict_path(xml,p,q,goal)
        old = getattr(self,'_previous',None)
        if not self.snapshot or not getattr(self,'_latest',None) or self._latest[0]!=self.snapshot['snapshot_id']:
            return out
        if self._repeat:
            out['repeated_view']='Same camera and joint inputs as last capture; no independent geometry.'
        if old and old[0]!=self._latest[0]:
            start = perf_counter()
            try:
                extra = compare(xml,old[2],p,out['joints'])
            except (ValueError,RuntimeError,OSError,KeyError) as exc:
                self.event('prior_depth_error', error=str(exc))
                extra = dict(status='historical comparison unavailable')
            out['prior_depth'] = dict(snapshot=old[0],step=old[1],
                                      seconds=perf_counter()-start,**extra)
        return out
