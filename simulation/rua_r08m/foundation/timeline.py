"""A sparse RGB-D notebook, using only observable regions and kinematics.

Same optical clock as Live. Association is by measured static rays, not by
label, task, renderer segmentation, hidden motion state or object identity.
"""
from types import SimpleNamespace
import numpy as np
from plan import fk
from rua_r08m.visible_change import pin, rays


def median_rgb(rgb):
    return np.round(np.median(rgb,axis=0),1).tolist()


class Timeline:
    anchor=None

    def __init__(self,s):
        self.run=s.run.name
        self.period=float(s.period_s)
        if not np.isfinite(self.period) or self.period<=0:
            raise ValueError('invalid optical clock')
        self.origin=fk(s.d)[:3,3].copy()
        self.start=float(s.d.time)

    def from_origin(self,point):
        if isinstance(point,dict):
            point=[point[k] for k in 'xyz']
        delta=1000*(np.asarray(point)-self.origin)
        return dict(at_s=round(self.start,6),delta_base_mm=np.round(delta,3).tolist())

    def observe(self,s,receipt):
        # A command, a rendered intermediate and a context-only historical review
        # never silently replace the last normal agent observation.
        self.anchor=None
        sid=receipt['snapshot_id']
        if sid!=s.snap or s.run.name!=self.run:
            raise ValueError('superseded_source')
        obs=s.cameras_by_id[sid,'d415']
        a=pin(self.run,len(s.ops),obs,s.members['d415'])
        if (a.ts!=float(s.d.time) or a.sid!=sid or a.camera!='d415' or
                len(a.regions)!=len(receipt['surfaces']['d415'])):
            raise ValueError('inconsistent_source')
        self.anchor=a

    def measure(self,rgb,z,K,T,sid,ts):
        old=self.anchor
        if old is None:
            return None
        if old.sid==sid or round(old.ts,6)>ts or old.run!=self.run:
            raise ValueError('invalid_time_or_run')
        dest=SimpleNamespace(depth=z,T=T,K=K)
        samples=[]
        for total,points,source in old.regions:
            _,nr,ids,x,y,dz=rays(points,dest)
            row=[len(ids),nr]
            if len(ids):
                row.extend([round(1000*float(np.median(dz)),2),
                            median_rgb(source[ids]),median_rgb(rgb[y,x])])
            samples.append(row)
        return dict(snapshot=old.sid,at_s=round(old.ts,6),patches=samples)

    @staticmethod
    def sequence(rows,period):
        # Preserve the directory of every sample. The pixel packet, calibration
        # and original measurements remain accessible through review_feedback.
        seq=[]
        for p in rows:
            r=p.get('reprojected') or {}
            seq.append([p['sim_s'],p['evidence_id'],r.get('patches')])
        a=next((p['reprojected'] for p in rows if p.get('reprojected')),None)
        return dict(camera='d415',period_requested_sim_s=period,
                    anchor_snapshot=a['snapshot'] if a else None,
                    fields='sim_s, evidence_id, patches in source surface order. Each patch: valid rays, '
                           'unique rays, median dz mm (+ farther), RGB before, RGB sampled. '
                           'No valid depth: counts only. Static projection, not tracking.',
                    samples=seq)
