"""Optional same-state reprojection of a selected surface into another captured RGB-D."""
import numpy as np
from agent import spec
from .local_regions import LocalRegions, source, recency
from .probability_regions import binding


def coverage(regions, region_id, destination):
    src=regions.obs
    a,b=src.identity,destination.identity
    if (a.camera==b.camera or a.source!=b.source or a.snapshot_id!=b.snapshot_id
            or not src.body.get('body_id') or src.body!=destination.body):
        raise ValueError('need distinct cameras and identical captured body')
    mask=regions.mask(region_id)
    points=src.view.xyz[mask & src.view.valid]
    if not len(points):
        raise ValueError('no valid source depth')
    projected=destination.project_evidence(src,points)['points']
    # One sample per destination pixel. Farther points at the same pixel must
    # not vote as new independent depth measurements.
    pixels={}
    behind=outside=inside=0
    for p in projected:
        if p['z_m']<=0:
            behind+=1
        elif not p['in_frame']:
            outside+=1
        else:
            inside+=1
            key=tuple(int(np.floor(x+.5)) for x in p['uv_px'])
            if key not in pixels or p['z_m']<pixels[key]['z_m']:
                pixels[key]=p
    box=None
    if pixels:
        xy=np.array(list(pixels))
        box=[*xy.min(axis=0).tolist(),*(xy.max(axis=0)+1).tolist()]
    delta=[p['depth_minus_expected_m'] for p in pixels.values() if p['depth_m'] is not None]
    return dict(region_id=region_id,source=vars(a).copy(),destination=vars(b).copy(),
        source_binding=regions.source_binding,destination_binding=binding(destination),
        source_pixels=int(mask.sum()),valid_source=len(points),behind=behind,outside=outside,
        inside=inside,unique_destination_pixels=len(pixels),valid_destination=len(delta),
        box_xyxy_exclusive=box,
        depth_minus_nearest_projected_m_p10_p50_p90=np.percentile(delta,[10,50,90]).tolist() if delta else None,
        visible=None,same_object=None,scope='Negative residual means nearer observed depth. Pixel rounding, other surfaces, self occlusion and calibration can all contribute. Box is projected coverage only.')


class CrossView(LocalRegions):
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        key=dict(type='string',minLength=1)
        api.append(spec('project_region_to_view',
            '把自选区域实测表面投到同状态另一相机的已有深度图。目标快照填snapshot_id，订阅填reference和该相机revision。无需第二次分割。返回覆盖、像素框和深度差（米），不认定可见、同物或遮挡，不产生新帧。',
            dict(query_id=key,region_id=key,camera=dict(type='string',enum=['d415','d435']),
                 snapshot_id=key,reference=key,revision=dict(type='integer',minimum=1),
                 source_kind=dict(type='string',enum=['snapshot','recorded_view'])),
            ['query_id','region_id','camera','source_kind']))
        api[-1]['function']['parameters']['oneOf']=[
            dict(properties=dict(source_kind=dict(const='snapshot')),required=['snapshot_id'],
                 **{'not':dict(anyOf=[dict(required=['reference']),dict(required=['revision'])])}),
            dict(properties=dict(source_kind=dict(const='recorded_view')),required=['reference','revision'],
                 **{'not':dict(required=['snapshot_id'])})]
        return cfg,api,prompt,budget

    def call(self,sim,name,args,events):
        if name!='project_region_to_view':
            return super().call(sim,name,args,events)
        reply=dict(executed=False,dispatched=False,action_authorization=None)
        try:
            data=dict(args)
            region=data.pop('region_id')
            src=self._load(sim,data.pop('query_id'))
            dest,archive=source(sim,**data)
            reply.update(coverage=coverage(src,region,dest),destination_archive=archive,
                         source_recency=recency(sim,src.obs,src.archive),
                         recency=recency(sim,dest,archive))
        except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
            reply['error']='archive unavailable' if isinstance(exc,OSError) else str(exc)[:180]
        return reply
