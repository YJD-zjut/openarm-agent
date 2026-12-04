"""Bounded read-only RGB-D/cache health sampling. No camera ownership or motion I/O.
Polls existing bridge; cannot measure native 30fps frame drops from this cache.
"""
import argparse,base64,concurrent.futures,datetime,json,time,urllib.request,urllib.error,zlib
from pathlib import Path
import cv2,numpy as np

def fetch(camera,path,root,index,save):
 start=time.monotonic();r={'camera':camera,'index':index,'request_start_unix_ns':time.time_ns()}
 try:
  with urllib.request.urlopen('http://127.0.0.1:18765'+path,timeout=3) as f:d=json.load(f);r['http']=f.status
  received=time.time_ns();meta=d['rgbd'];intr=meta['intrinsics'];raw=zlib.decompress(base64.b64decode(d['depth_m_f32le_zlib_base64'],validate=True));depth=np.frombuffer(raw,dtype='<f4').reshape(intr['height'],intr['width']);jpeg=base64.b64decode(d['image']['data_base64'],validate=True);rgb=cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR)
  assert rgb is not None and rgb.shape[:2]==depth.shape,'RGB/depth size mismatch';assert depth.shape==(480,640),'Unexpected image size'
  valid=np.isfinite(depth)&(depth>0);red=(rgb[:,:,2].astype(float)>1.35*rgb[:,:,1])&(rgb[:,:,2].astype(float)>1.35*rgb[:,:,0])&(rgb[:,:,2]>70);center=valid[160:320,240:400];v=depth[valid]
  r.update(success=True,revision=d['revision'],image_received_ns=d['image']['received_unix_ns'],color_ms=meta['color_timestamp_ms'],depth_ms=meta['depth_timestamp_ms'],clock_domain=meta['color_timestamp_domain'],image_age_ms=(received-d['image']['received_unix_ns'])/1e6,joint_age_ms=(received-d['joint_state']['stamp_ns'])/1e6,rgb_depth_delta_ms=abs(meta['color_timestamp_ms']-meta['depth_timestamp_ms']),joint_color_delta_ms=abs(meta['color_timestamp_ms']-d['joint_state']['stamp_ns']/1e6),valid_fraction=float(valid.mean()),center_valid_fraction=float(center.mean()),red_pixels=int(red.sum()),red_valid_fraction=float(valid[red].mean()) if red.sum()>50 else None,depth_quantiles_m=np.quantile(v,[.1,.5,.9]).tolist() if len(v) else None,zero_fraction=float((depth==0).mean()),nonfinite_count=int((~np.isfinite(depth)).sum()),joint_positions=d['joint_state']['position'])
  if save:
   p=root/f'{camera}_{index:04d}';p.with_suffix('.jpg').write_bytes(jpeg);np.save(str(p)+'_depth.npy',depth);metaonly={k:x for k,x in d.items() if k not in ['image','depth_m_f32le_zlib_base64']};metaonly['image']={k:x for k,x in d['image'].items() if k!='data_base64'};p.with_suffix('.json').write_text(json.dumps(metaonly,indent=2))
  return r,valid,red,rgb,depth
 except urllib.error.HTTPError as e:r.update(success=False,http=e.code,error=e.read().decode(errors='replace')[:500])
 except Exception as e:r.update(success=False,error=type(e).__name__+': '+str(e))
 finally:r['latency_ms']=(time.monotonic()-start)*1000
 return r,None,None,None,None

def stats(values):
 a=np.array([v for v in values if v is not None],float);return None if not len(a) else dict(min=float(a.min()),median=float(np.median(a)),p95=float(np.quantile(a,.95)),max=float(a.max()))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--seconds',type=float,default=120);ap.add_argument('--hz',type=float,default=5);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();assert 1<=a.seconds<=300 and 1<=a.hz<=10;a.output.mkdir(parents=True,exist_ok=False);rows=[];counts={};redcounts={};n={};first={};end=time.monotonic()+a.seconds;index=0;start=time.monotonic();print('OUTPUT',str(a.output),flush=True)
 with (a.output/'samples.jsonl').open('w') as log,concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
  while time.monotonic()<end:
   tick=time.monotonic();save=index in [0,int(a.seconds*a.hz/2)] or end-tick<1/a.hz
   futures=[pool.submit(fetch,c,p,a.output,index,save) for c,p in [('d435','/observation/local_rgbd'),('d415','/observation/global_rgbd')]]
   for f in futures:
    r,v,red,rgb,depth=f.result();rows.append(r);log.write(json.dumps(r)+'\n');log.flush()
    if v is not None:
     c=r['camera'];counts[c]=counts.get(c,np.zeros(v.shape,np.uint32))+v;redcounts[c]=redcounts.get(c,np.zeros(v.shape,np.uint32))+red;n[c]=n.get(c,0)+1
     if c not in first:first[c]=rgb
   index+=1
   if index%50==0:print('elapsed_s',round(time.monotonic()-start,1),'samples',len(rows),'errors',sum(not r['success'] for r in rows),flush=True)
   remaining=1/a.hz-(time.monotonic()-tick)
   if remaining>0:time.sleep(remaining)
 report={'duration_s':time.monotonic()-start,'requested_hz_per_camera':a.hz,'hardware_commands':0,'camera_restarts':0,'native_frame_drop_rate_measured':False,'limitations':['Samples existing latest-frame HTTP cache, not every native camera frame','No cable replacement, single-camera isolation, motion or flex test','Depth zeros alone do not identify USB data loss'],'cameras':{}}
 for c in ['d435','d415']:
  allrows=[r for r in rows if r['camera']==c];ok=[r for r in allrows if r['success']];timestamps=np.array([r['color_ms'] for r in ok]);dt=np.diff(timestamps);summary={'requests':len(allrows),'successes':len(ok),'errors':[r for r in allrows if not r['success']],'duplicate_sampled_frames':int((dt==0).sum()),'backward_timestamps':int((dt<0).sum()),'sampled_source_gap_ms':stats(dt.tolist()),'latency_ms':stats([r.get('latency_ms') for r in allrows])}
  for key in ['image_age_ms','joint_color_delta_ms','rgb_depth_delta_ms','valid_fraction','center_valid_fraction','red_valid_fraction']:summary[key]=stats([r.get(key) for r in ok])
  if ok:
   summary['all_zero_depth_frames']=sum(r['valid_fraction']==0 for r in ok);summary['nonfinite_depth_frames']=sum(r['nonfinite_count']>0 for r in ok);summary['joint_position_spans_rad']=np.ptp([r['joint_positions'] for r in ok],axis=0).tolist();frequency=counts[c]/n[c];np.save(a.output/f'{c}_valid_frequency.npy',frequency);heat=cv2.applyColorMap(np.uint8(frequency*255),cv2.COLORMAP_TURBO);cv2.imwrite(str(a.output/f'{c}_valid_frequency.png'),heat);summary['persistent_invalid_fraction']=float((frequency==0).mean());summary['variable_validity_fraction']=float(((frequency>0)&(frequency<1)).mean());summary['always_valid_fraction']=float((frequency==1).mean())
  report['cameras'][c]=summary
 (a.output/'summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
