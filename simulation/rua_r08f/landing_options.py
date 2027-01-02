"""Metered, read-only remeasurement at a reconciled landing interruption.

Do not assume the original lift image, table or IK is still current. Use
only public photos, FK, the measured closing reference and the same scratch
route checks as the post-lift display. These samples never become commands.
"""
import numpy as np
from rua_r08m.foundation.signals import check_source
from .carry_change import AREA_STOP
from .landing_depth import prior,validate
from .support_map import mapped
from .level_sample import propose
from .observed_sweep import sweep_view


def sample(run,cid,r,op,previous,stages,*,alternatives=None,details=None):
    notice=r.get('landing_observation') or {}
    pub=r['feedback_end']
    ref=r['motion_readback']
    start=op['actual_before']['sim_time']
    end=op['actual_after']['sim_time']
    step,=[x for x in stages if x['label']=='carry' and x['initial_time']==start]
    folder,meta=check_source(run,pub['evidence_id'])
    if (not r.get('attempt_id') or op['tool']!='place_on_support'
            or r.get('reason')!=AREA_STOP or op.get('reason')!=AREA_STOP
            or op.get('halted') is not False or r.get('halted') is not False
            or op.get('execution_unknown') or r.get('execution_unknown')
            or op.get('status')!='stopped' or r.get('status')!='stopped'
            or r.get('partial') is not True or op.get('partial') is not True
            or r.get('dispatched') is False or r.get('stages')!=['carry'] or op['stages']!=['carry']
            or notice.get('anchor')!=op['observation_before'] or not notice['historical']
            or not notice['evidence_id'] or not start<notice['sim_s']<=end
            or not op['attempt_id']==r['attempt_id']==pub['attempt_id']
            or not len(previous)+1==op['operation_number']==r['operation_number']==pub['operation']
            or pub['phase']!='after_return' or meta['call_id']!=cid or meta['public']!=pub
            or ref['start_s']!=start or ref['end_s']!=end or step['finished_time']!=end
            or pub['sim_s']!=round(end,6) or pub['slider_mm']!=ref['observed_end']['slider_mm']
            or pub['tcp_base_m']!=ref['observed_end']['tcp_base_m']):
        raise ValueError('unbound interruption')
    src=prior(previous,stages,start)
    if src is None:return
    grasp,close=src
    wrist=grasp['alignment']['estimate']['d435']
    if not wrist or wrist['edge']:return
    A=validate(close['actual_tcp'])
    plane=close['plane_reference']
    high,low=plane['observed_height_m'],plane['estimated_offset_m']
    if not 0<low<=high:return
    obs=mapped(folder,meta,high,low,wrist,proposal=propose)
    if alternatives is not None:
        # Only for independent posterior comparison with previously tested XY.
        obs=dict(obs,rows=[[x,y] for x,y in alternatives])
    out=sweep_view(run,cid,r,A,wrist,obs,high,low,details=details)
    if alternatives is not None:return out['rows']
    if any(r[4:7]!=[out['window_cells'],0,0] or len(r)!=8 for r in out['rows']):
        raise ValueError('invalid sampled support')
    return dict(source=pub['evidence_id'],at_s=pub['sim_s'],wrist=grasp['alignment']['snapshot_id'],
        checked=out['checked'],fixed_patches=out['fixed_patches'],moving_patch_match=out['moving_patch_match'],
        columns='Base XY m, nearest edge mm, visible level square side mm, box sweep',
        rows=[r[:4]+r[7:] for r in out['rows']],
        scope='After interrupted carry. Level patches from both cameras. Sparse IK, carry, '
              'lower and open retreat with assumed rigid wrist box and visible D415 top boxes. '
              'Occluded geometry, grip and support unknown. Other XY possible. No authorization.')
