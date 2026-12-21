"""Read-only access to the same episode's existing snapshot store, including internal frames."""
import base64,hashlib,io,math
from PIL import Image
from agent import spec

def info(sim,sid,camera):
    obs=sim.cameras_by_id[sid,camera]
    ident=obs.identity
    body=sim.memory.body(sid)['measurement']
    if (ident.snapshot_id!=sid or ident.state_id!=sid or ident.camera!=camera
            or body['state_id']!=sid or ident.frame!=body['frame']
            or not math.isfinite(ident.time_s) or body['time_s']!=ident.time_s):
        raise ValueError('snapshot_binding')
    return dict(snapshot_id=sid,camera=camera,sim_s=ident.time_s,
                source=ident.source,historical=sid!=sim.snap)

def fetch(sim,snapshot_id,camera):
    row=info(sim,snapshot_id,camera)
    buf=io.BytesIO()
    Image.fromarray(sim.cameras_by_id[snapshot_id,camera].rgb).save(buf,format='PNG')
    raw=buf.getvalue()
    label=f"Archived {camera} / {snapshot_id} / {row['sim_s']:.6f} sim s"
    return dict(**row,sha256=hashlib.sha256(raw).hexdigest(),action_snapshot=False,
                executed=False,new_observation=False,
                _images=[dict(type='text',text=label),dict(type='image_url',image_url=dict(
                    url='data:image/png;base64,'+base64.b64encode(raw).decode('ascii')))])

class SnapshotArchive:
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        tools.extend([
            spec('snapshot_catalog','只读。本轮已采快照的相机和时间索引，包括控制器中途为对准而采的图。采样稀疏，不是持续记录。',{},[]),
            spec('review_snapshot','按索引回看单张原图，可用sample_evidence查同步几何。不刷新当前状态，不授予动作权限。',
                 dict(snapshot_id=dict(type='string',minLength=1),camera=dict(type='string',enum=['d415','d435'])),
                 ['snapshot_id','camera'])])
        return cfg,tools,prompt,budget

    def call(self,s,n,a,ev):
        if n in ('snapshot_catalog','review_snapshot'):
            try:
                if n=='review_snapshot':return fetch(s,**a)
                return dict(frames=[info(s,*k) for k in s.cameras_by_id],executed=False,action_snapshot=False)
            except (KeyError,ValueError):return dict(error='unknown_or_inconsistent_snapshot',dispatched=False)
        return super().call(s,n,a,ev)

    def images_for(self,s,n,a,result):
        if n=='review_snapshot':return result.pop('_images',[])
        return super().images_for(s,n,a,result)

    def available_since(self,s,before):
        return [info(s,*k) for k in s.cameras_by_id if k not in before]
