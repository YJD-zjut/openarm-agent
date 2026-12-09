import sys,json,zlib,base64,itertools
from pathlib import Path
import numpy as np,cv2
from scipy.spatial.transform import Rotation
import argparse
root=Path(__file__).resolve().parents[3]
parser=argparse.ArgumentParser(description='Offline saved RGB-D support fit; no ROS or scene writes')
parser.add_argument('--observation',type=Path,required=True)
parser.add_argument('--preview',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--attachment',type=Path)
parser.add_argument('--corridor',type=Path)
parser.add_argument('--table-roi',type=int,nargs=4,required=True)
parser.add_argument('--top-polygon',type=int,nargs=8,required=True)
args=parser.parse_args()
sys.path[:0]=[str(root/'src'),str(root/'integrations/codex_openarm_mcp/src'),str(root/'integrations/codex_openarm_mcp/offline')]
from openarm_mcp.grasp_preview import preload_geometry
from planning.object_grasp import mask_surface
from support_pose import generate_support_candidate
_,_,_,model,hand,T=preload_geometry()
d=json.loads(args.observation.read_text());meta=d['rgbd'];intr=meta['intrinsics']
depth=np.frombuffer(zlib.decompress(base64.b64decode(d['depth_m_f32le_zlib_base64'])),dtype='<f4').reshape(intr['height'],intr['width'])
image=cv2.imdecode(np.frombuffer(base64.b64decode(d['image']['data_base64']),np.uint8),1)
table=np.zeros(depth.shape,np.uint8);x0,y0,x1,y1=args.table_roi;table[y0:y1,x0:x1]=1
top=cv2.fillConvexPoly(np.zeros(depth.shape,np.uint8),np.array(args.top_polygon).reshape(4,2),1)
def points(mask):
 y,x=np.where(mask&np.isfinite(depth)&(depth>0));r=np.c_[(x-intr['ppx'])/intr['fx'],(y-intr['ppy'])/intr['fy'],np.ones(len(x))]
 g=meta['depth_from_color'];p=r*((depth[y,x]-g['z_translation_m'])/(r@np.array(g['z_row'])))[:,None]
 return p@T[:3,:3].T+T[:3,3]
supported,pt,n,fit=mask_surface(table,depth,meta,T);normal=T[:3,:3]@n
normal*=1 if normal[2]>0 else -1
point=T[:3,:3]@pt+T[:3,3];plane={'normal':normal.tolist(),'offset_d':float(-normal@point)}
_,tp,tn,tf=mask_surface(top,depth,meta,T)
cloud=points(top);a=T[:3,:3]@tp+T[:3,3];v=T[:3,:3]@tn
cloud=cloud[abs((cloud-a)@v)<.002]
old=json.loads(args.preview.read_text())['geometry_evidence']['surface']
r=generate_support_candidate(old,cloud,plane,support_evidence={'resting_on_table':True,'source':'saved current D415 operator-supervised visible top/table regions','revision':d['revision']})
r['table_patch_pixels']=args.table_roi;r['top_polygon_pixels']=np.array(args.top_polygon).reshape(4,2).tolist()
r['revision']=d['revision'];r['live_scene_written']=False;r['motion_commands']=0

from scipy.spatial.transform import Rotation
table_obj=json.loads((root/'config/scene/measured_20261130.json').read_text())['protected']['front_table']['value']
def transform(p):
 t=np.eye(4);t[:3,3]=[p['position'][k] for k in 'xyz'];t[:3,:3]=Rotation.from_quat([p['orientation'][k] for k in 'xyzw']).as_matrix();return t
t=transform(table_obj['pose'])@transform(table_obj['primitive_poses'][0]);pn=t[:3,2];pp=t[:3,3]+pn*table_obj['primitives'][0]['dimensions'][2]/2
def measure(surface):
 n=np.array(surface['normal_base']);x=np.array(surface['major_axis_base']);rotation=np.c_[x,np.cross(n,x),n]
 center=np.array(surface['top_center_base_m'])-.025*n
 half=float(np.sum(abs(pn@rotation))*.025)
 return {'center_distance_to_planning_table_mm':float((center-pp)@pn)*1000,
   'normal_half_extent_mm':half*1000,'planning_table_gap_mm':float((center-pp)@pn-half)*1000,
   'observed_support_gap_mm':float(center@normal+plane['offset_d']-np.sum(abs(normal@rotation))*.025)*1000}
r['geometry_comparison']={'raw':measure(old)}
if r['accepted']:r['geometry_comparison']['support_constrained']=measure(r['support_surface'])
if args.attachment:
 attachment=json.loads(args.attachment.read_text())
 original=attachment['world_object'];wt=transform(original['pose'])
 dimensions=original['primitives'][0]['dimensions']
 corners=np.array(list(itertools.product(*[[-v/2,v/2] for v in dimensions])))
 def gap(world):return float(np.min((corners@world[:3,:3].T+world[:3,3]-pp)@pn))
 record={'original_recorded_attachment_gap_mm':gap(wt)*1000}
 if r['accepted']:
  surface=r['support_surface'];n=np.array(surface['normal_base']);x=np.array(surface['major_axis_base'])
  corrected=np.eye(4);corrected[:3,:3]=np.c_[x,np.cross(n,x),n]
  corrected[:3,3]=np.array(surface['top_center_base_m'])-.025*n
  record['support_attachment_gap_mm']=gap(corrected)*1000
  if args.corridor:
   corridor=json.loads(args.corridor.read_text())
   local=np.linalg.inv(np.asarray(attachment['actual_tcp']))@corrected
   record['saved_rejected_sample_gap_with_support_mm']=gap(model.forward(corridor['rejected_q'])@local)*1000
   record['original_rejected_sample_gap_mm']=corridor['signed_clearance_m']*1000
   record['sample_is_historical_not_new_path']=True
 r['recorded_attachment_comparison']=record

r['lift_planning']='NOT VERIFIED: support gap calculation is not carried collision or path validation'
args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(r,indent=2))
print(r['accepted'],r['rejection_reasons'],r.get('metrics',{}))
