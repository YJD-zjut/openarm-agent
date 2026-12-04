"""Capture real dual RGB-D and request GPT top faces; preview only, no motion APIs."""
import base64,json,time,zlib,argparse
from pathlib import Path
from urllib.request import urlopen
import numpy as np
from openarm_agent.vlm import GPTBackend


def capture(out,camera,path):
 with urlopen('http://127.0.0.1:18765'+path,timeout=6) as response:r=json.load(response)
 image=r['image'];jpeg=base64.b64decode(image.pop('data_base64'),validate=True)
 intr=r['rgbd']['intrinsics'];depth=np.frombuffer(zlib.decompress(base64.b64decode(r.pop('depth_m_f32le_zlib_base64'))),dtype='<f4').reshape(intr['height'],intr['width'])
 (out/f'{camera}.jpg').write_bytes(jpeg);np.save(out/f'{camera}_depth.npy',depth);(out/f'{camera}.json').write_text(json.dumps(r,indent=2));return r,jpeg


def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=True)
 frames=[]
 for camera,path in [('d435','/observation/local_rgbd'),('d415','/observation/global_rgbd')]:
  r,jpeg=capture(out,camera,path);frames.append((r,jpeg))
 prompt=('Two real 640x480 images. Image 1: right wrist D435. Image 2: fixed chest D415. '
 'Select the red 50 mm cube as the grasp target. Choose a suitable parallel-jaw strategy from the actual views; no strategy is fixed. auto requests program comparison of top_down, side and oblique candidates. Uncertain strategy must use auto or undetermined. Return JSON with skill (prepare_grasp or observe), grasp_mode (top_down/side/oblique/auto/undetermined), strategy_reason, '
 'd435 and d415 objects, each containing target_visible boolean, corners_1000 (four top-face [u,v] corners clockwise or null), '
 'corner_evidence (four entries observed/occluded_inferred/offscreen_inferred, or []), uncertainty_px and reason. '
 'Coordinates use u=1000*x/639 and v=1000*y/479. Do not clamp off-image inferred coordinates. '
 'Estimate TOP face only, not side faces. Occlusion/cropping may be inferred from visible edges and cube geometry when supported; '
 'otherwise use null and explain. Do not output movement directions or robot coordinates. This is a read-only geometry preview.')
 model=GPTBackend();report={'prompt':prompt,'hardware_commands':0,'execution_authorized':False,'image_order':['d435','d415'],'revisions':[r['revision'] for r,_ in frames]}
 try:report['answer'],_=model.complete(prompt,images=[j for _,j in frames],max_tokens=900)
 except (OSError,ValueError) as e:report['error']=str(e)
 report['call']=model.last_call;(out/'model_faces.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print({'output':str(out),'answer':report.get('answer'),'error':report.get('error')},flush=True)
if __name__=='__main__':main()
