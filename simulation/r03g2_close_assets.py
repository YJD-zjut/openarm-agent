"""Hash-deduplicated minimal FK evidence. Restore changes file paths only."""
from pathlib import Path
import json,hashlib,gzip,sys,xml.etree.ElementTree as ET
import numpy as np
import mujoco as mj
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'r03c_data/G2-close-assets'
TAGS=['G2S'+x for x in ('03','04','05','09','24','25','26','43')]
def sha(b):return hashlib.sha256(b).hexdigest()
def signature(m):
 return {k:sha(np.asarray(getattr(m,k)).tobytes()) for k in ('qpos0','body_pos','body_quat','body_mass','body_inertia','jnt_pos','jnt_axis','jnt_range','geom_pos','geom_quat','geom_size','geom_type','mesh_vert','mesh_face','actuator_ctrlrange')}
def export():
 OUT.mkdir(exist_ok=True)
 blobs={}
 def add(b):
  h=sha(b);f=OUT/(h+'.gz')
  if not f.exists():f.write_bytes(gzip.compress(b,mtime=0))
  assert gzip.decompress(f.read_bytes())==b
  blobs[h]=dict(bytes=len(b),compressed_bytes=f.stat().st_size,compressed_sha256=sha(f.read_bytes()))
  return h
 rows={};assets={}
 for tag in TAGS:
  old=json.loads((ROOT/'r03c_data'/tag/'files.json').read_bytes())
  run=ROOT/'runs'/json.loads((ROOT/'r03c_data'/(tag+'.json')).read_bytes())['id']
  x=(run/'actual.xml').read_bytes();b=(run/'0.npz').read_bytes()
  assert sha(x)==old['actual.xml'] and sha(b)==old['0.npz']
  rows[tag]=dict(run=run.name,xml=add(x),packet=add(b))
  for el in ET.fromstring(x).iter():
   if 'file' in el.attrib:
    p=Path(el.attrib['file']);raw=p.read_bytes();assets[str(p)]=dict(blob=add(raw),suffix=p.suffix)
 m=mj.MjModel.from_xml_path(str(run/'actual.xml'))
 report=dict(schema='G2 FK assets v1',source='06b7f2596f304ea26a5053e1b39f4fd56628d7e6',mujoco=mj.__version__,cases=rows,assets=assets,blobs=blobs,model_signature=signature(m),scope='Original XML/packets and all XML file dependencies. Restore rebases paths, preserves originals and verifies compiled numeric model. Not a full raw episode or a new physical replay.')
 (OUT/'manifest.json').write_text(json.dumps(report,indent=2))
 print('blobs',len(blobs),'compressed_bytes',sum(x['compressed_bytes'] for x in blobs.values()))
def restore(target):
 a=json.loads((OUT/'manifest.json').read_bytes())
 if mj.__version__!=a['mujoco']:raise ValueError('FK model requires mujoco '+a['mujoco'])
 target=Path(target).resolve();target.mkdir(parents=True,exist_ok=True)
 def blob(h):
  f=OUT/(h+'.gz');b=f.read_bytes();meta=a['blobs'][h]
  assert sha(b)==meta['compressed_sha256'];raw=gzip.decompress(b)
  assert sha(raw)==h and len(raw)==meta['bytes'];return raw
 assets=target/'assets';assets.mkdir(exist_ok=True)
 mapping={}
 for original,v in a['assets'].items():
  f=assets/(v['blob']+v['suffix']);data=blob(v['blob'])
  if f.exists():assert f.read_bytes()==data
  else:f.write_bytes(data)
  mapping[original]=str(f)
 for tag,row in a['cases'].items():
  run=target/'runs'/row['run'];run.mkdir(parents=True,exist_ok=True)
  source=blob(row['xml']);packet=blob(row['packet']);tree=ET.fromstring(source)
  for e in tree.iter():
   if 'file' in e.attrib:e.set('file',mapping[e.attrib['file']])
  rebased=ET.tostring(tree)
  for name,data in [('actual.source.xml',source),('actual.xml',rebased),('0.npz',packet)]:
   f=run/name
   if f.exists():assert f.read_bytes()==data,'existing evidence differs: '+str(f)
   else:f.write_bytes(data)
  m=mj.MjModel.from_xml_path(str(run/'actual.xml'));assert signature(m)==a['model_signature']
  provenance=dict(tag=tag,original_xml_sha256=row['xml'],packet_sha256=row['packet'],rebased_xml_sha256=sha(rebased),rewritten_only='file attributes',model_numeric_signature_match=True,manifest_sha256=sha((OUT/'manifest.json').read_bytes()))
  (run/'FK-RESTORE.json').write_text(json.dumps(provenance,indent=2))
 print('restored',len(a['cases']),'cases',target)
if __name__=='__main__':
 if sys.argv[1:]==['export']:export()
 elif len(sys.argv)==3 and sys.argv[1]=='restore':restore(sys.argv[2])
 else:raise SystemExit('export OR restore <new raw root>')
