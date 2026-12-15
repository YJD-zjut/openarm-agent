"""Supplemental evidence for Panda. No motion dispatch or access to evaluation."""
from .perception import query,digest
from bridge11 import MetricView,uid,put
from agent import spec
from PIL import Image
import os,subprocess,json,time,select
import numpy as np


class Clip:
    worker=None
    def close(self):
        if self.worker:
            self.worker.kill()
            self.worker.wait()
            self.worker=None

    def predict(self,folder,rgb,text):
        if not self.worker:
            self.worker=subprocess.Popen(['../../v10/cpu/bin/python','clipha.py','../../v10/clip'],
                text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                env=dict(os.environ,PYTHONPATH='../../v10/torchlib'))
        w=self.worker
        path=folder/uid()
        image=path.with_suffix('.raw.png')
        scores=path.with_suffix('.npy')
        Image.fromarray(rgb).save(image)
        print(json.dumps([str(image),text,str(scores)]),file=w.stdin,flush=True)
        if not select.select([w.stdout],[],[],45)[0] or w.stdout.readline().strip()!='done':
            self.close()
            raise RuntimeError('clip worker')
        return np.load(scores,allow_pickle=False),dict(version='999e0328',input_rgb=digest(rgb),asset=path.name)


def view(s,cam):
    d=s.data
    k=d[cam+'_K']
    return MetricView(d[cam],d[cam+'_z'],d[cam+'_T'],
        dict(fx=k[0,0],fy=k[1,1],ppx=k[0,2]+.5,ppy=k[1,2]+.5),s.snap,cam,'libero','world')


class Pool:
    def __init__(self):
        self.clip=Clip()
        self.rows={}
        self.cache={}
        self.cost=0
        self.by_turn={}

    def inspect(self,s,a,turn):
        if not s.snap or s.snap!=a['snapshot_id'] or s.carry is not None or s.locked:
            raise ValueError('stale or loaded')
        cam,text,box=a['camera'],a['query'],a['box']
        if not text.strip() or len(text)>128 or box[2]<=box[0] or box[3]<=box[1]:
            raise ValueError('invalid query')
        v=view(s,cam)
        log=s.scene.ledger
        stamp=(digest(v.image),digest(v.depth),json.dumps(v.source,sort_keys=True),float(s.data['surface']))
        key=(s.snap,text,tuple(box),stamp)
        if key in self.cache:
            log.emit('provider_cache',ref=self.cache[key]['reference'],new_observation=False)
            return dict(self.cache[key],cache=True)
        if self.cost>=4 or self.by_turn.get(turn,0)>=2:
            return dict(status='unknown',reason='review_budget')
        self.cost+=1
        self.by_turn[turn]=self.by_turn.get(turn,0)+1
        providers=[]
        for name,options in [('clip',dict(predict=lambda rgb,q:self.clip.predict(s.run,rgb,q))),
                             ('depth',dict(box=box,depth_floor=stamp[-1]))]:
            t=time.monotonic()
            meta={}
            regions=[]
            try:
                meta,parts=query(v,text,**options)
                for mask,features in parts:
                    token=uid()
                    np.save(s.run/(token+'.mask.npy'),mask)
                    self.rows[token]=(s.snap,cam,text,stamp,meta,features,mask)
                    regions.append(dict(id=token,box_px=features['bbox_xyxy'],pixels=features['pixels'],
                                        score=features['mean_mask_response'] if name=='clip' else None))
                state='ok' if regions else 'empty'
            except (ValueError,RuntimeError,OSError) as ex:
                state='error'
                meta=dict(error=str(ex)[:160])
            log.emit('provider',schema='ha.2',backend=name,state=state,observation=log.obs,
                     op=s.ops,sim_time=float(s.data['time']),source=v.source,query=text,roi=box,
                     bgr=stamp[0],depth=stamp[1],meta=meta,regions=regions,elapsed=time.monotonic()-t)
            providers.append(dict(backend=name,status=state,candidates=regions[:3]))
        ref=log.emit('review',op=s.ops,observation=log.obs,turn=turn)
        result=dict(reference=ref,cache=False,providers=providers,scope='384px xyxy, unverified, grasp preview only')
        if all(p['status']!='error' for p in providers):self.cache[key]=result
        return result

    def preview(self,s,token):
        snap,cam,text,stamp,meta,features,mask=self.rows[token]
        if not s.snap or s.snap!=snap or s.carry is not None or s.locked:
            raise ValueError('stale candidate')
        evidence=s.scene
        def selected(v,q,box,folder):
            if (digest(v.image),digest(v.depth),json.dumps(v.source,sort_keys=True),float(s.data['surface']))!=stamp:
                raise ValueError('changed input')
            row=dict(id=token,source=v.source,query=text,segmentation=meta,region=features,geometry=v.geometry(mask))
            put(folder/(token+'.json'),row)
            Image.fromarray(mask.astype('uint8')*255).save(folder/(token+'.png'))
            return row,mask
        from types import SimpleNamespace
        try:
            s.scene=SimpleNamespace(measure=selected)
            s.measure(cam,text,None,snap)
            result=s.preview(token)
        finally:
            s.scene=evidence
            s.items.pop(token,None)
        evidence.ledger.emit('selected',observation=evidence.ledger.obs,candidate=token,mask=digest(mask),
                             previews=[a['preview_id'] for a in result['options']])
        return result


def enable(t,mode,pool):
    from copy import deepcopy
    setup,call=t.setup,t.call
    def setup_review():
        cfg,api,text,budget=setup()
        if mode=='HD':
            params=deepcopy(next(x['function']['parameters'] for x in api if x['function']['name']=='locate_object'))
            api.append(spec('inspect_regions','空手时按当前图和框复核。文本找全图，深度查框内。返回候选可通过prepare_grasp_preview使用。',
                            params['properties'],params['required']))
        return cfg,api,text,budget
    def dispatch(s,n,a,e):
        turn=len(e['requests'])-1
        if mode=='HD' and n=='inspect_regions':return pool.inspect(s,a,turn)
        if n=='prepare_grasp_preview' and a['object_id'] in pool.rows:return pool.preview(s,a['object_id'])
        result=call(s,n,a,e)
        if mode=='HF' and n=='locate_object' and s.carry is None and result.get('id'):
            try:result['review']=pool.inspect(s,a,turn)
            except ValueError as ex:result['review']=dict(status='invalid',reason=str(ex))
        return result
    t.setup=setup_review
    t.call=dispatch
    t.system+=(' 空手定位附加独立复核。' if mode=='HF' else ' 空手时可按需使用inspect_regions复核目标。')
    t.system+=' 复核候选id只可用于prepare_grasp_preview的object_id。框为384像素坐标。候选不保证身份，原预览仍有效。'
