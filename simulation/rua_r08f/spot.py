"""Optional cue for spending the existing advisory read on a sampled change.

The only measurements used to nominate a frame are those available to
review_feedback. No object label, task, fixture clock, state or motion stop.
"""
import base64
from pathlib import Path
import numpy as np
from .upstream.frame_diff import FrameDiffGate, SceneChangeMonitor


def nominate(projection):
    """Compare measured source and current RGB medians on static rays.

    One cell per existing patch. Large depth disagreement makes static
    correspondence uncertain, not proof that a point is the robot/occluded.
    """
    if not projection:
        return []
    depth_mm=1000*SceneChangeMonitor().depth_jump_m
    gate=FrameDiffGate(grid_h=1,grid_w=1)
    matches=[]
    for i,row in enumerate(projection['patches']):
        if len(row)!=5 or min(row[:2])<=0 or not abs(row[2])<depth_mm:
            continue
        rgb=np.asarray(row[3:5],dtype=float)
        if rgb.shape!=(2,3) or not np.all((0<=rgb)&(rgb<=255)):
            continue
        gate.commit('patch',rgb[:1,None,:])
        if gate.update('patch',rgb[1:,None,:]).changed:
            matches.append(i)
    return matches


def images(run,anchor,public,current):
    """A prior normal observation and a new in-motion observation, both D415."""
    src=public['reprojected']
    key=src['snapshot']
    if (not isinstance(key,str) or len(key)!=32 or any(c not in '0123456789abcdef' for c in key)
            or anchor.run!=run.name or anchor.sid!=key or anchor.camera!='d415'
            or round(anchor.ts,6)!=src['at_s'] or src['at_s']>public['sim_s']
            or current[0].get('text')!='d415' or current[1].get('type')!='image_url'):
        raise ValueError('invalid source for paired visual reading')
    raw=base64.b64encode((Path(run)/(key+'d415.png')).read_bytes()).decode('ascii')
    return [dict(type='text',text=f"Earlier d415, snapshot {key}, {src['at_s']} s"),
            dict(type='image_url',image_url=dict(url='data:image/png;base64,'+raw)),
            dict(type='text',text=f"Current d415, {public['sim_s']} s"),current[1]]
