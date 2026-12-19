"""Optional measured-only interface. Never return a contact identity or executable preview."""
import numpy as np
from agent import spec
from model import axes
from planning.grasp_frames import tool_rotation, unit
from rua_g.geometry import patch_width, vector
from rua_g.open import Open


def measure(patch, closing_base, depth_below_top_m, approach_base=None):
    y=unit(closing_base,'closing')
    h=patch['height']
    if not np.isfinite(h) or not 0 < depth_below_top_m < h:
        raise ValueError('contact center outside assumed height')
    if patch['edge']:
        raise ValueError('incomplete rectangle')
    out=dict(closing_base=y.tolist(), assumed_center_base_m=(
             vector(patch['top'])-depth_below_top_m*axes[:,2]).tolist(),
             top_projection_m=patch_width(patch,y), execution_authorized=False,
             full_width_m=None, opening_verified=False,
             assumption='visible rectangular patch parallel to the measured table, hidden shape unknown')
    if approach_base is not None:
        if abs(unit(approach_base,'approach')@y)>1e-6:
            raise ValueError('nonorthogonal axes')
        out['R_base_tcp']=tool_rotation(approach_base,y,[0,0,1],[0,1,0]).tolist()
    return out


class Queries(Open):
    def setup(self):
        cfg,tools,task,budget=super().setup()
        vec=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)
        tools.append(spec('measure_grasp_axes',
            '只读。对已选顶面，指定 Base 闭合方向（TCP Y）、沿桌面法向向下的假设深度米，可选接近方向（TCP Z）。'
            '返回可见矩形在该方向投影及假设夹持中心。非完整物宽、可执行抓点或碰撞许可。',
            dict(snapshot_id=dict(type='string'),camera=dict(type='string',enum=['d415','d435']),
                 index=dict(type='integer',minimum=0),closing_base=vec,approach_base=vec,
                 depth_below_top_m=dict(type='number',exclusiveMinimum=0)),
            ['snapshot_id','camera','index','closing_base','depth_below_top_m']))
        return cfg,tools,task,budget

    def call(self,s,n,a,ev):
        if n!='measure_grasp_axes':
            return super().call(s,n,a,ev)
        sid,cam,i=a['snapshot_id'],a['camera'],a['index']
        if not sid or sid!=s.snap or sid!=s.stamp:
            raise ValueError('stale snapshot')
        if type(i)!=int or not 0<=i<len(s.views[cam]):
            raise ValueError('invalid index')
        return dict(snapshot_id=sid,camera=cam,index=i,**measure(
            s.views[cam][i],a['closing_base'],a['depth_below_top_m'],a.get('approach_base')))


def visible_projection(obs, box, direction, current_state):
    """Native pixels only. The caller selects both the image region and axis."""
    if obs.identity.frame != 'base':
        raise ValueError('expected base geometry')
    roi = obs.region(box, current_state)
    left, top, right, bottom = box
    valid = roi['valid']
    points = obs.view.xyz[top:bottom, left:right][valid]
    axis = unit(vector(direction), 'direction')
    if not np.isclose(axis @ axis, 1.):
        raise ValueError('invalid direction norm')
    out = dict(source=roi['source'], box_xyxy=list(box), axis_base=axis.tolist(),
               selected=int(valid.size), valid=len(points), full_width_m=None,
               execution_authorized=False, interval_m=None, visible_span_m=None,
               limitation='Includes all valid ROI surfaces, possibly background, robot or several objects. '
                          'Missing surfaces unknown. No identity, clearance or grasp conclusion.')
    if len(points):
        distances = points @ axis
        if not np.isfinite(distances).all():
            raise ValueError('invalid measured projection')
        out['interval_m'] = [float(distances.min()), float(distances.max())]
        out['visible_span_m'] = float(np.ptp(distances))
    return out


class RegionQueries(Queries):
    """Separate opt-in variant, preserves the earlier 12/13-tool conditions."""
    def setup(self):
        cfg, tools, task, budget = super().setup()
        tools.append(spec('project_visible_region',
            '只读。选择快照、相机、原图像素框[左,上,右,下)和Base方向。'
            '返回框内全部有效表面沿此方向的投影区间与跨度米，可能混入背景。无顶面或身份要求，不表示物宽或可抓。',
            dict(snapshot_id=dict(type='string'), camera=dict(type='string',enum=['d415','d435']),
                 box=dict(type='array',items=dict(type='integer', minimum=0),minItems=4,maxItems=4),
                 direction_base=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)),
            ['snapshot_id','camera','box','direction_base']))
        return cfg, tools, task, budget

    def call(self, s, n, a, ev):
        if n != 'project_visible_region':
            return super().call(s,n,a,ev)
        sid, cam = a['snapshot_id'], a['camera']
        obs = s.cameras_by_id.get((sid,cam))
        if obs is None or (obs.identity.snapshot_id,obs.identity.camera,obs.identity.state_id)!=(sid,cam,sid):
            raise ValueError('observation_identity')
        return visible_projection(obs,a['box'],a['direction_base'],s.snap or '')
