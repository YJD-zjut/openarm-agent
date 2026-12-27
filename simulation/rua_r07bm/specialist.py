"""Local read-only description on source-bound, uncropped native observations."""
from time import monotonic_ns
import numpy as np

from rua_r06m.probability_regions import segment_observation
from .changes import contrast


def measure(obs, query, predict):
    before = monotonic_ns()
    regions = segment_observation(obs, query, predictor=predict)
    latest = monotonic_ns()
    rows = regions.page()['regions']
    for r in rows:
        mask = regions.labels == r['label']
        good = mask & obs.view.valid
        r.update(median_rgb=np.median(obs.rgb[mask], axis=0).tolist(),
                 visible_median_m=np.median(obs.view.xyz[good], axis=0).tolist() if good.any() else None)
    return dict(query=query, started_ns=before, decoded_ns=latest, binding=regions.source_binding,
                state_id=obs.identity.state_id, camera=obs.identity.camera,
                time_s=obs.identity.time_s, threshold=regions.threshold,
                peak_response=float(regions.probability.max()), regions=rows,
                backend=regions.metadata, authority=None), regions


def check_rays(regions, reference, current):
    """Evidence, not permission. Recompare static rays at the selected region.

    Fixed D415 is useful here. A moving camera needs explicit correspondence,
    so return unknown there rather than treating the same pixels as the object.
    """
    obs = regions.obs
    if not all(np.array_equal(other.K, obs.K) and other.rgb.shape == obs.rgb.shape
               and other.view.source['T_base_camera'] == obs.view.source['T_base_camera']
               and other.identity.camera == obs.identity.camera
               and other.identity.frame == obs.identity.frame
               for other in (reference,current)):
        return dict(status='view_changed', regions=[])
    regions.verify()
    report = []
    for r in regions.page()['regions']:
        mask = (regions.labels == r['label']) & obs.view.valid
        before, after = mask & reference.view.valid, mask & current.view.valid
        def stats(earlier, later, other, valid):
            if not valid.any():
                return None
            _, change, weight = contrast(earlier, later)
            return dict(support_pixels=int(valid.sum()), rgb=np.median(other.rgb[valid], axis=0).tolist(),
                        depth_abs_difference_m=float(np.median(np.abs(other.view.depth[valid]-obs.view.depth[valid]))),
                        weight=float(weight[valid].mean()), change=float(change[valid].mean()),
                        visible_median_m=np.median(other.view.xyz[valid], axis=0).tolist())
        report.append(dict(label=r['label'], before=stats(reference,obs,reference,before),
                           after=stats(obs,current,current,after)))
    return dict(status='fixed_rays', regions=report,
                caveat='Same rays can see another surface. No identity, stability, load or action grant.')
