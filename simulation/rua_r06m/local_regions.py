"""Optional local professional perception on actual source-selected observations.

No capture, motion, semantic identity assignment, goal selection or new permission.
Existing PreviewRelocate tools remain. Queries persist to the episode evidence dir.
"""
import base64
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic_ns

import numpy as np
from agent import spec
from openarm_mcp.segment import png_mask
from rua_r04.history import frame
from rua_r04b.review import info
from rua_perception.observation import Observation
from .autonomous import PreviewRelocate
from .visible_change import compare
from .probability_regions import ProbabilityRegions,segment_observation


def source(sim,*,source_kind,camera,snapshot_id=None,reference=None,revision=None):
    if source_kind=='snapshot':
        if not snapshot_id or reference is not None or revision is not None:
            raise ValueError('snapshot_id required without recording reference/revision')
        info(sim,snapshot_id,camera)
        original=sim.cameras_by_id[snapshot_id,camera]
        # The legacy snapshot Observation only embeds state_id/time. Obtain the
        # richer measurement by that exact captured ID, never from current FK.
        body=sim.memory.body(snapshot_id)['measurement']
        obs=Observation(original.identity,original.rgb,original.view.depth,original.K,
                        np.asarray(original.view.source['T_base_camera']),body)
        archive=dict(source_kind=source_kind,camera=camera,snapshot_id=snapshot_id)
    elif source_kind=='recorded_view':
        if snapshot_id is not None or not reference or type(revision) is not int:
            raise ValueError('recording reference/revision required without snapshot_id')
        event,obs=frame(sim,reference,revision)
        if camera!=event['camera']:raise ValueError('camera does not match recording revision')
        archive=dict(source_kind=source_kind,camera=camera,reference=reference,revision=revision)
    else:raise ValueError('unknown source_kind')
    return obs,archive


def recency(sim,obs,archive=None):
    """Time coincidence, source currentness and action references are independent."""
    now=getattr(getattr(sim,'d',None),'time',None)
    active=getattr(sim,'snap',None)
    i=obs.identity
    same=None if now is None else now==i.time_s
    result=dict(captured_sim_s=i.time_s,index_as_of_sim_s=now,
                age_sim_s=None if now is None else now-i.time_s,
                historical=None if same is None else not same,same_sim_time=same,
                matches_active_action_snapshot=active==i.state_id,
                action_authorization=None,new_capture=False,executed=False)
    if archive is None:
        return result
    if archive['camera']!=i.camera:
        raise ValueError('camera identity mismatch')
    if archive['source_kind']=='snapshot':
        if archive['snapshot_id']!=i.snapshot_id:
            raise ValueError('snapshot identity mismatch')
        if not result['matches_active_action_snapshot']:
            result['historical']=True
        return result
    ref,rev=archive['reference'],archive['revision']
    stream=sim.subscriptions[ref]
    if archive['source_kind']!='recorded_view' or type(rev)!=int or not 1<=rev<=len(stream.log):
        raise ValueError('invalid frame address')
    e=stream.log[rev-1]
    if (e['run'],e['reference'],e['revision'],e['camera'],e['state_id'],e['snapshot_id'],e['time_s'])!=(
            sim.run.name,ref,rev,i.camera,i.state_id,i.snapshot_id,i.time_s):
        raise ValueError('stream record does not match observation')
    # Same test as Stream.read when the actual subscription head is available.
    head=getattr(stream,'latest',{}).get(i.camera)
    latest=None if head is None else head is e
    stale=same is False or latest is False or e['invalidated_by'] is not None
    result.update(reference=ref,revision=rev,latest_for_camera=latest,
                  invalidated_by=e['invalidated_by'],
                  historical=True if stale else False if latest and same else None)
    return result


class LocalRegions(PreviewRelocate):
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        api.extend([
            spec('segment_evidence','可选本地CLIPSeg。按自行指定的已有快照/订阅帧和自然语言描述推理，不拍新图。返回所有连通区域的来源及查询ID，可按需分页、测量。区域不保证物体身份；未知/空结果保留。',
                dict(source_kind=dict(type='string',enum=['snapshot','recorded_view']),
                     camera=dict(type='string',enum=['d415','d435']),description=dict(type='string',minLength=1,maxLength=160),
                     snapshot_id=dict(type='string',minLength=1),reference=dict(type='string',minLength=1),revision=dict(type='integer',minimum=1)),
                ['source_kind','camera','description']),
            spec('read_semantic_regions','只读上次专业查询。自行指定分页/面积条件，或region_id取该区域原始Mask与可见RGB-D几何；不重推理、不创建动作快照。微小碎片也可查，不等于多个物体。',
                dict(query_id=dict(type='string',minLength=1),after=dict(type='integer',minimum=0),
                     limit=dict(type='integer',minimum=1),min_pixels=dict(type='integer',minimum=1),
                     region_id=dict(type='string',minLength=1),include_mask=dict(type='boolean')),
                ['query_id'])])
        fields=['first_query_id','first_region_id','second_query_id','second_region_id']
        api.append(spec('compare_visible_regions',
            '只读比较自行选定的两个不同时刻可见区域，按采集时间从早到晚。返回Base位移及静止、刚性随手两种假设的差异（米）。遮挡、视角和分割误差可产生表观位移，不确认同物或持有。',
            {k:dict(type='string',minLength=1) for k in fields},fields))
        return cfg,api,prompt,budget

    def _store(self,sim,regions,archive,start,end):
        directory=sim.run/'local-semantic-regions'
        directory.mkdir(exist_ok=True)
        query=regions.identity
        dest=directory/(query+'.npz')
        if not dest.exists():
            np.savez_compressed(dest,probability=regions.probability)
        capture=directory/(query+'-source.npz')
        if not capture.exists():
            obs=regions.obs
            np.savez_compressed(capture,rgb=obs.rgb,z=obs.view.depth,K=obs.K,
                T=np.asarray(obs.view.source['T_base_camera']),
                body=json.dumps(obs.body,sort_keys=True,allow_nan=False),
                identity=json.dumps(obs.identity.__dict__,sort_keys=True,allow_nan=False))
        meta=dict(query_id=query,archive=archive,description=regions.description,
                  source_file=capture.name,source_sha256=sha256(capture.read_bytes()).hexdigest(),
                  backend=regions.metadata,threshold=regions.threshold,binding=regions.source_binding,
                  probability_sha256=sha256(dest.read_bytes()).hexdigest(),run=sim.run.name)
        record=directory/(query+'.json')
        if record.exists():
            # The region identity binds captured inputs and the probability map.
            # Invocation timings and request IDs belong to the per-call journal.
            old=json.loads(record.read_bytes())
            stable=lambda m: {k:v for k,v in m.items() if k!='backend'}
            if stable(old)!=stable(meta) or old['backend'].get('weights_sha256')!=meta['backend'].get('weights_sha256'):
                raise ValueError('query identity collision')
        else:
            with record.open('x') as f:json.dump(meta,f,allow_nan=False)
        with (directory/'queries.jsonl').open('a') as f:
            print(json.dumps(dict(query_id=query,start_ns=start,end_ns=end,backend=regions.metadata,
                 meaning='actual local professional call; not source capture, agent delivery or control'),allow_nan=False),file=f)
        return meta

    def segment_once(self,obs,description):
        return segment_observation(obs,description)

    def region_context(self,regions,region):
        return {}

    @staticmethod
    def _load(sim,query_id):
        if not isinstance(query_id,str) or len(query_id)!=64 or any(c not in '0123456789abcdef' for c in query_id):
            raise ValueError('invalid query ID')
        directory=sim.run/'local-semantic-regions'
        record=directory/(query_id+'.json')
        if not record.is_file():raise ValueError('unknown query ID')
        meta=json.loads(record.read_bytes())
        if meta['run']!=sim.run.name or meta['query_id']!=query_id:
            raise ValueError('foreign query')
        if meta['source_file']!=query_id+'-source.npz':
            raise ValueError('foreign source filename')
        if sha256((directory/meta['source_file']).read_bytes()).hexdigest()!=meta['source_sha256']:
            raise ValueError('captured source archive changed')
        raw=directory/(query_id+'.npz')
        if sha256(raw.read_bytes()).hexdigest()!=meta['probability_sha256']:
            raise ValueError('probability archive changed')
        obs,archive=source(sim,**meta['archive'])
        with np.load(raw,allow_pickle=False) as data:
            result=ProbabilityRegions(obs,data['probability'],meta['description'],meta['backend'],threshold=meta['threshold'])
        if result.identity!=query_id or result.source_binding!=meta['binding']:
            raise ValueError('query source changed')
        result.archive=archive
        return result

    def call(self,sim,name,args,events):
        if name not in ('segment_evidence','read_semantic_regions','compare_visible_regions'):
            return super().call(sim,name,args,events)
        try:
            if name=='compare_visible_regions':
                first=self._load(sim,args['first_query_id'])
                second=self._load(sim,args['second_query_id'])
                comparison=compare(first,args['first_region_id'],second,args['second_region_id'],
                                   first_run=sim.run.name,second_run=sim.run.name)
                return dict(comparison=comparison,first_recency=recency(sim,first.obs,first.archive),
                            second_recency=recency(sim,second.obs,second.archive),executed=False,
                            dispatched=False,action_authorization=None)
            if name=='segment_evidence':
                data=dict(args);description=data.pop('description')
                obs,archive=source(sim,**data)
                start=monotonic_ns()
                result=self.segment_once(obs,description)
                end=monotonic_ns()
                meta=self._store(sim,result,archive,start,end)
                return dict(query_id=meta['query_id'],result=result.page(),
                            recency=recency(sim,obs,archive),professional_inference_s=(end-start)/1e9)
            data=dict(args);key=data.pop('query_id')
            region=data.pop('region_id',None);include=data.pop('include_mask',False)
            if type(include) is not bool:raise ValueError('include_mask must be boolean')
            result=self._load(sim,key)
            if region is None:
                if include:raise ValueError('include_mask requires region_id')
                return dict(query_id=key,result=result.page(**data),recency=recency(sim,result.obs,result.archive))
            if data:raise ValueError('region geometry and pagination are separate queries')
            reply=dict(query_id=key,region_id=region,geometry=result.geometry(region),
                       recency=recency(sim,result.obs,result.archive),semantic_object_id=None)
            reply.update(self.region_context(result,region))
            # Match the existing captured-source recency, including motion after last snapshot.
            reply['geometry']['source']['historical']=reply['recency']['historical']
            if include:
                mask=png_mask(result.mask(region))
                reply['_images']=[dict(type='text',text='Captured semantic response mask, not object identity or a new camera image.'),
                    dict(type='image_url',image_url=dict(url='data:image/png;base64,'+mask))]
            return reply
        except OSError:
            return dict(error='local evidence unavailable',executed=False,dispatched=False,action_authorization=None)
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            return dict(error=str(exc)[:240],executed=False,dispatched=False,action_authorization=None)

    def images_for(self,sim,name,args,result):
        if name=='read_semantic_regions':return result.pop('_images',[])
        return super().images_for(sim,name,args,result)
