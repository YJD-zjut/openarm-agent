"""Read-only geometry, only on the actor's own successful surface queries."""
from copy import deepcopy
import json
import numpy as np


def pad_bounds(hand):
    pads=[b for b in hand['boxes'] if b['link'].endswith('_tip')]
    if len(pads)!=2:
        raise ValueError('no pad pair')
    rot=np.array(hand['site_to_world'])
    centers=np.array([p['center_site_m'] for p in pads]) @ rot.T
    half=np.array([p['half_site_m'] for p in pads]) @ abs(rot.T)
    limits=np.array(hand['site_world_m'])+np.array([(centers-half).min(0),(centers+half).max(0)])
    if not np.isfinite(limits).all():
        raise ValueError('invalid bounds')
    return limits


def describe(hand,point):
    bounds=pad_bounds(hand)
    z=bounds[:,2]
    tip_z=z-hand['site_world_m'][2]
    jaw=hand['jaw_axis_world']
    return dict(tcp_world_m=hand['site_world_m'],jaw_axis_world=jaw,
                pad_world_z_m=z.tolist(),pad_z_minus_tcp_m=tip_z.tolist(),
                surface_z_minus_lowest_pad_m=float(point[2]-z[0]),
                scope='Current two pad outer bounds. Negative means surface below both pads. '
                      'For unchanged orientation and opening, add pad offsets to any proposed absolute TCP Z. '
                      'One surface, not object extent, grasp advice or permission.')


class SpatialRead:
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for t in tools:
            f=t['function']
            if f['name']=='surface_point':
                f['description']+=' Also compares this surface height to current finger pad bounds.'
            if f['name'] in ('move','preview_move'):
                props=f['parameters']['properties']
                props['xyz_m']=dict(props['xyz_m'],description=(
                    'world: endpoint [X,Y,Z] in metres. [0,0,d] targets X=Y=0, Z=d. '
                    'world_delta: offset [dx,dy,dz] in metres. [0,0,d] preserves world X,Y. '
                    'TCP frames use local axes.'))
        return tools

    def feedback(self,cid,result):
        if (result.get('status')=='read' and 'world_m' in result and 'query' in result
                and not self.unknown and not self.log.inflight):
            sn=self.snapshot
            state=self.current()
            if (sn and sn['snapshot_id']==result['query'].get('snapshot_id') and
                sn['state_id']==result.get('state_id')==state['id']):
                try:
                    h=json.loads(str(self.arm.data['hand']))
                    if h['time']!=state['time'] or h['time']!=result['measured_sim_s']:
                        raise ValueError('hand sample time')
                    result=dict(result,pad_relation=describe(h,result['world_m']))
                except (KeyError,TypeError,ValueError,IndexError) as err:
                    result=dict(result,pad_relation={'unknown':type(err).__name__})
        return super().feedback(cid,result)
