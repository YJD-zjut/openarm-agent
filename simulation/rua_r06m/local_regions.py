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


def recency(sim,obs):
    now=getattr(getattr(sim,'d',None),'time',None)
    active=getattr(sim,'snap',None)
    return dict(captured_sim_s=obs.identity.time_s,index_as_of_sim_s=now,
                historical=None if now is None else now!=obs.identity.time_s,
                same_sim_time=None if now is None else now==obs.identity.time_s,
                matches_active_action_snapshot=active==obs.identity.state_id,
                action_authorization=None,new_capture=False,executed=False)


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
        if record.exists() and json.loads(record.read_bytes())!=meta:
            raise ValueError('query identity collision')
        if not record.exists():record.write_text(json.dumps(meta,allow_nan=False))
        with (directory/'queries.jsonl').open('a') as f:
            print(json.dumps(dict(query_id=query,start_ns=start,end_ns=end,
                 meaning='actual local professional call; not source capture, agent delivery or control'),allow_nan=False),file=f)
        return meta

    def _load(self,sim,query_id):
        if not isinstance(query_id,str) or len(query_id)!=64 or any(c not in '0123456789abcdef' for c in query_id):
            raise ValueError('invalid query ID')
        directory=sim.run/'local-semantic-regions'
        meta=json.loads((directory/(query_id+'.json')).read_bytes())
        if meta['run']!=sim.run.name or meta['query_id']!=query_id:
            raise ValueError('foreign query')
        if meta['source_file']!=query_id+'-source.npz':
            raise ValueError('foreign source filename')
        if sha256((directory/meta['source_file']).read_bytes()).hexdigest()!=meta['source_sha256']:
            raise ValueError('captured source archive changed')
        raw=directory/(query_id+'.npz')
        if sha256(raw.read_bytes()).hexdigest()!=meta['probability_sha256']:
            raise ValueError('probability archive changed')
        obs,_=source(sim,**meta['archive'])
        with np.load(raw,allow_pickle=False) as data:
            result=ProbabilityRegions(obs,data['probability'],meta['description'],meta['backend'],threshold=meta['threshold'])
        if result.identity!=query_id or result.source_binding!=meta['binding']:
            raise ValueError('query source changed')
        return result

    def call(self,sim,name,args,events):
        if name not in ('segment_evidence','read_semantic_regions'):
            return super().call(sim,name,args,events)
        try:
            if name=='segment_evidence':
                data=dict(args);description=data.pop('description')
                obs,archive=source(sim,**data)
                start=monotonic_ns()
                result=segment_observation(obs,description)
                end=monotonic_ns()
                meta=self._store(sim,result,archive,start,end)
                return dict(query_id=meta['query_id'],result=result.page(),
                            recency=recency(sim,obs),professional_inference_s=(end-start)/1e9)
            data=dict(args);key=data.pop('query_id')
            region=data.pop('region_id',None);include=data.pop('include_mask',False)
            if type(include) is not bool:raise ValueError('include_mask must be boolean')
            result=self._load(sim,key)
            if region is None:
                if include:raise ValueError('include_mask requires region_id')
                return dict(query_id=key,result=result.page(**data),recency=recency(sim,result.obs))
            if data:raise ValueError('region geometry and pagination are separate queries')
            reply=dict(query_id=key,region_id=region,geometry=result.geometry(region),
                       recency=recency(sim,result.obs),semantic_object_id=None)
            # Match the existing captured-source recency, including motion after last snapshot.
            reply['geometry']['source']['historical']=reply['recency']['historical']
            if include:
                mask=png_mask(result.mask(region))
                reply['_images']=[dict(type='text',text='Captured semantic response mask, not object identity or a new camera image.'),
                    dict(type='image_url',image_url=dict(url='data:image/png;base64,'+mask))]
            return reply
        except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
            return dict(error=str(exc)[:240],executed=False,dispatched=False,action_authorization=None)

    def images_for(self,sim,name,args,result):
        if name=='read_semantic_regions':return result.pop('_images',[])
        return super().images_for(sim,name,args,result)
