"""Optional pixel history over an existing recording; no event or object labels."""
import numpy as np
from agent import spec
from rua_r04a.relations import relation
from rua_r04.history import History, frame


def measure(s, reference, camera, box, after=0):
    stream=getattr(s,'subscriptions',{}).get(reference)
    if stream is None:
        raise ValueError('unknown_reference')
    if type(after) is not int or not 0<=after<=len(stream.log):
        raise ValueError('invalid_cursor')
    if not any(e['camera']==camera for e in stream.log):
        raise ValueError('camera_not_recorded')
    rows=[]
    prev=None
    previous=None
    for i in range(after+1,len(stream.log)+1):
        if stream.log[i-1]['camera']!=camera:
            continue
        e,obs=frame(s,reference,i)
        roi=obs.region(box)
        extra=relation(previous,e,obs.body)
        previous=e
        rgb,z,ok=roi['rgb'],roi['depth_m'],roi['valid']
        row=dict(cue_and_hand=extra,revision=i,t=e['time_s'],rgb_median=np.median(rgb,axis=(0,1)).tolist(),
                 valid_pixels=int(ok.sum()),depth_median_m=float(np.median(z[ok])) if ok.any() else None,
                 contacts=e['contacts'],status=e['status'],identity=e['identity'])
        if prev is not None:
            a,b,c,cal,t=prev
            both=c&ok
            row.update(dt_s=e['time_s']-t,same_camera_transform=cal==e['calibration_sha256'],
                       mean_abs_rgb=float(np.mean(np.abs(rgb.astype(float)-a))),
                       common_valid=int(both.sum()),
                       median_depth_change_m=float(np.median(z[both]-b[both])) if both.any() else None)
        rows.append(row)
        prev=rgb,z,ok,e['calibration_sha256'],e['time_s']
    return dict(reference=reference,camera=camera,box=box,after=after,cursor=len(stream.log),
                samples=rows,action_snapshot=False,executed=False,
                meaning='Fixed pixels, native RGB 0..255; simulation seconds. Motion, occlusion, lighting or appearance can change them. '
                        'Status/identity refer only to optional stream cue, not ROI ownership. Errors (m) compare stationary, TCP translation and rigid motion on a visible cue assuming correspondence. Finger changes are sampled, not proof of pickup or drop. '
                        'Use reference and revision for original images; unsampled intervals unknown.')


class RegionHistory(History):
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        tools.append(spec('read_recorded_region','按需读取已录相机固定像素区域在运动期间的逐帧颜色、深度、指接触和图像变化。'
                          'box=[左,上,右,下]右下不含。after为可选起始游标（不含）。回看原图用read_watch_images。'
                          '不自动录制或识别物体；视角、光照、遮挡也会改变像素。',
                          dict(reference=dict(type='string',minLength=1),camera=dict(type='string',enum=['d415','d435']),
                               box=dict(type='array',minItems=4,maxItems=4,items=dict(type='integer',minimum=0)),
                               after=dict(type='integer',minimum=0)),['reference','camera','box']))
        return cfg,tools,prompt,budget

    def call(self,s,n,a,ev):
        if n!='read_recorded_region':
            return super().call(s,n,a,ev)
        try:
            return measure(s,**a)
        except (ValueError,IndexError,KeyError,OSError) as exc:
            return dict(error=str(exc),dispatched=False)
