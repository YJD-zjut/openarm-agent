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
