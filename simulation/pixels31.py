"""Post hoc segmentation audit only after all actors exit."""
from oracle13 import *
import cv2, hashlib
from PIL import Image
R=Path('runs')
def read(p):return json.loads(p.read_text())
for k in ['P7','J7','P8','J8']:
 p=R/read(R/'QA18f'/k/'run.json')['run']
 cfg=read(p/'config.json');scene=R/'cross14'/str(cfg['fixture14'])
 target={'P':'chocolate_pudding_1','J':'orange_juice_1'}[k[0]]
 env=OffScreenRenderEnv(bddl_file_name=str((scene/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
 try:
  env.seed(101);env.reset();e=env.env;m=e.sim.model
  t=json.loads((p/'evaluation/trace.jsonl').read_text().splitlines()[9])
  env.set_init_state(np.load(scene/"states.npy")[0]);cam=read(scene/"cameras.json")["far"];idx=m.camera_name2id("agentview")
  m.cam_pos[idx]=cam["pos"];m.cam_quat[idx]=cam["quat"];m.cam_fovy[idx]=cam["fovy"];e.sim.forward()
  rendered=[]
  render=e.sim.render
  def hook(*args,**kwargs):
   res=render(*args,**kwargs)
   if kwargs.get('camera_name')=='agentview':
    rendered.append((res[0][::-1].copy(),render(384,384,camera_name='agentview',segmentation=True)[::-1].copy()))
   return res
  e.sim.render=hook
  for _ in range(10):obs=env.step(np.r_[np.zeros(6),-1.])[0]
  assert np.array_equal(env.get_sim_state(),t["state"])
  rgb,seg=rendered[-1]
  a=json.loads(read(p/'1.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
  im=np.load(p/"1.npz")["agentview"]
  print(k,'diff',np.sum(im!=rgb))
  assert np.array_equal(im,rgb)
  assert np.array_equal(obs['agentview_image'][::-1],im)
  ids=[g for g,b in enumerate(m.geom_bodyid) if (m.body_id2name(b) or '').startswith(target+'_')]
  truth=(seg[:,:,0]==5)&np.isin(seg[:,:,1],ids)
  assert truth.any()
  Image.fromarray(truth.astype('uint8')*255).save('../../'+k+'.png')
  def iou(mask):return round(float((truth&mask).sum()/(truth|mask).sum()),4)
  prob=np.load(R/'text31'/(k+'.npy'))
  n,l,s,_=cv2.connectedComponentsWithStats((prob>=.5).astype('uint8'))
  results=dict(key=k,rgb=hashlib.sha256(rgb.tobytes()).hexdigest(),target=int(truth.sum()),hit=int((truth&(prob>=.5)).sum()),max=float(prob[truth].max()),parts=sorted([(int(s[i,4]),iou(l==i)) for i in range(1,n) if s[i,4]>=20],reverse=True))
  for mode in ['GA','GB','GC','GD']:
   path=R/read(R/(mode+'18f')/k/'run.json')['run']
   ev=read(path/'events.json')
   mask=np.zeros_like(truth)
   if len(ev['calls'])>1:
    r=ev['calls'][1]['result']
    if 'id' in r:mask=np.asarray(Image.open(path/(r['id']+'.png')))>0
   results[mode]=iou(mask)
  print('PIX',json.dumps(results),flush=True)
 finally:env.close()
