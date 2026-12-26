"""Read-only placement probes. Only the caller supplies locations."""
import numpy as np
from agent import spec
from rua_r06m.reach_band import wrist_bands
from plan import PADS, fk
from rua_r05m.placement_preview import PlacementPreview, preview


def describe_at(sim, value):
    from rua_r06m.relative_placement import relative_placement
    result = relative_placement(value)
    if result is value:
        return result
    g = value["geometry"]
    offset = fk(sim.d)[:3,:3] @ np.asarray(g["wrist_axis_point_in_tcp"])
    bands = wrist_bands(dict(g, base_wrist_offset_m=offset.tolist()))
    if bands is not None:
        result["relative_geometry"]["nominal_radial_bounds"] = bands
    return result


def probe(sim, snapshot_id, points, *, describe=None):
    sim.current(snapshot_id)
    if not isinstance(points, list) or not points:
        raise ValueError('nonempty_points_required')
    tcp = fk(sim.d).copy()
    op = len(sim.ops)
    t = float(sim.d.time)
    rows = []
    for point in points:
        row = dict(request=point)
        rows.append(row)
        if not isinstance(point,dict) or set(point)!={'frame','x_m','y_m'}:
            row['error']='invalid_point'
            continue
        x,y=point['x_m'],point['y_m']
        if not all(type(v) in (int,float) and np.isfinite(float(v)) for v in (x,y)):
            row['error']='invalid_metres'
            continue
        frame=point['frame']
        if frame=='base_xy':
            xy=np.array([x,y],dtype=float)
        elif frame=='base_offset':
            xy=tcp[:2,3]+[x,y]
        else:
            row['error']='unknown_frame'
            continue
        row['base_xy_m']=xy.tolist()
        try:
            r=preview(sim,snapshot_id,*xy.tolist())
        except ValueError as exc:
            row['error']=str(exc)
            continue
        if describe is not None:
            details=describe(r).get("relative_geometry")
            if details is not None:
                row["relative_geometry"]=details
        row.update(nominal_clear=r['nominal_route_found'],checks=r['checks'],
                   table_center_margins_m=r['geometry']['table_edge_margins_xy'])
    sim.current(snapshot_id)
    if op!=len(sim.ops) or t!=float(sim.d.time):
        raise ValueError('changed_during_query')
    return dict(snapshot_id=snapshot_id,operation_number=op,sim_s=t,
                base_tcp_m=tcp[:3,3].tolist(),pad_contacts=sorted(PADS & sim.touch()),
                rigid_payload_registered=sim.planner.payload is not None,
                rows=rows,executed=False,dispatch_authorization=None,
                scope='Local yaw samples and rigid swept geometry. Predicted pairs only. '
                      'Global feasibility, support, retention and release unknown.')


class Space(PlacementPreview):
    def descriptor(self, sim):
        return getattr(self, "describe_placement", None)

    def setup(self):
        cfg,api,prompt,budget=super().setup()
        # Keep box valid as a containment check for either selection mode.
        contact = next(t['function'] for t in api if t['function']['name']=='select_contact')
        contact['parameters']['oneOf'] = [
            {'required':['pixel'], 'not':{'required':['index']}},
            {'required':['index'], 'not':{'anyOf':[{'required':['pixel']},
                                                    {'required':['center_base_m']}]}},
        ]
        contact['description'] += (' pixel 和 index 必须且只能填一个。box 仅约束所选像素，'
                                   '不能独立选点。center_base_m 仅可随 pixel 提供。')
        item=dict(type='object',properties=dict(
            frame=dict(type='string',enum=['base_xy','base_offset']),
            x_m=dict(type='number'),y_m=dict(type='number')),
            required=['frame','x_m','y_m'],additionalProperties=False)
        api.append(spec('placement_probes',
            '持物时只读对比自选桌面落点。base_xy 为 Base 绝对坐标，base_offset 为从当前 TCP 沿 Base X、Y 的偏移，单位米。按原顺序返回各点局部路线及预测干涉，不选点、不执行。',
            dict(snapshot_id=dict(type='string'),points=dict(type='array',items=item,minItems=1)),
            ['snapshot_id','points']))
        return cfg,api,prompt,budget

    def call(self,sim,name,args,events):
        if name=='placement_probes':
            try:
                return probe(sim,describe=self.descriptor(sim),**args)
            except (TypeError,ValueError,OverflowError) as e:
                return dict(error=str(e)[:140],executed=False)
        return super().call(sim,name,args,events)

class BodySpace(Space):
    """Add spatial context only to explicit previews, never to dispatch."""
    def describe_placement(self, value):
        from rua_r06m.relative_placement import relative_placement
        return relative_placement(value)

    def call(self,sim,name,args,events):
        result=super().call(sim,name,args,events)
        if name=='check_placement' and isinstance(result,dict):
            return self.descriptor(sim)(result)
        return result


class RadialSpace(BodySpace):
    """Same checker and action authority, with nominal radial bounds."""
    def descriptor(self, sim):
        return lambda value: describe_at(sim, value)


class AxisSpace(RadialSpace):
    """Research variant only. Keep frozen RadialSpace and original routes unchanged."""
    def descriptor(self, sim):
        from .axis_scope import axis_scope
        previous = super().descriptor(sim)
        def describe(value):
            result = previous(value)
            relative = result.get('relative_geometry')
            if relative is not None and 'nominal_radial_bounds' in relative:
                g = result['geometry']
                offset = fk(sim.d)[:3,:3] @ np.asarray(g['wrist_axis_point_in_tcp'])
                axes = axis_scope(dict(g, base_wrist_offset_m=offset.tolist()))
                if axes is not None:
                    relative['nominal_axis_scope'] = axes
            return result
        return describe
