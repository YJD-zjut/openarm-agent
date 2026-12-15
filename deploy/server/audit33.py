import sys,json,time,hashlib
from pathlib import Path
import numpy as np
mode=sys.argv[1]
P=Path(sys.argv[2])
def read(p):return json.loads(p.read_text())
def run(arm,key):
    r=P/'results/A31-Y5DKdA1D'/arm/'a21/simulation/runs'
    return r/read(r/'QA18f'/key/'run.json')['run']
if mode=='prepare':
    from PIL import Image
    rows=[]
    for arm in ['base1','base2','local1','local2']:
        for key in ['P72','J73','J74','P75']:
            p=run(arm,key)
            for c in read(p/'events.json')['calls']:
                i=c['i']
                if c['tool']!='locate_object':continue
                a=json.loads(read(p/f'{i}.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
                if i!=1 and (key!='J73' or a['query']!='basket'):continue
                cam=a['camera']
                assert cam=='agentview'
                s=10 if i==1 else 104
                ref=np.asarray(Image.open(p/(a['snapshot_id']+cam+'.png')))
                for f in sorted(p.glob('*.npz'),key=lambda f:int(f.stem)):
                    d=np.load(f)
                    if cam in d and d['steps']==s and np.array_equal(d[cam][26:,32:],ref[26:,32:]):break
                else:raise ValueError((arm,key,i))
                r=c['result']
                mask=np.asarray(Image.open(p/(r['id']+'.png')))>0 if 'id' in r else np.zeros((384,384),bool)
                j=len(rows)
                rows.append(dict(arm=arm,key=key,i=i,step=s,frame=f.name,run=p.name,args=a,result=r,sha=hashlib.sha256(f.read_bytes()).hexdigest()))
                np.savez_compressed(f'in{j}',rgb=d[cam],A=mask,z=d[cam+'_z'],K=d[cam+'_K'],T=d[cam+'_T'],surface=d['surface'])
    assert len(rows)==20
    Path('rows.json').write_text(json.dumps(rows,indent=2))
    sys.exit()
rows=read(Path('rows.json'))
if mode=='infer':
    import torch,transformers
    from PIL import Image
    from transformers import CLIPSegProcessor,CLIPSegForImageSegmentation
    model=P/'models/clipseg-a33'
    print(torch.__version__,transformers.__version__,torch.cuda.get_device_name())
    proc=CLIPSegProcessor.from_pretrained(model,local_files_only=True)
    net=CLIPSegForImageSegmentation.from_pretrained(model,local_files_only=True,use_safetensors=True).eval().cuda()
    @torch.inference_mode()
    def predict(q):
        t=time.monotonic()
        x=proc(text=[q],images=[im],padding=True,return_tensors='pt').to('cuda')
        y=net(**x).logits
        prob=torch.nn.functional.interpolate(y.reshape(1,1,352,352),(384,384),mode='bilinear',align_corners=False).sigmoid().cpu().numpy()[0,0]
        print(j,q,round(time.monotonic()-t,5),float(prob.max()))
        return prob
    for j,r in enumerate(rows):
        im=Image.fromarray(np.load(f'in{j}.npz')['rgb'])
        np.savez_compressed(f'p{j}',B=predict(r['args']['query']),N=predict('banana') if r['step']==10 else [])
    print('peak',torch.cuda.max_memory_allocated())
def xyz(d):
    y,x=np.indices((384,384))
    k=d['K']
    return (np.stack((x,y,np.ones_like(x)),2)@np.linalg.inv(k).T*d['z'][...,None])@d['T'][:3,:3].T+d['T'][:3,3]
if mode=='masks':
    import cv2
    def cc(m):
        n,l,s,_=cv2.connectedComponentsWithStats(m.astype('uint8'))
        if n==1 or max(s[1:,4])<20:return np.zeros_like(m)
        return l==1+s[1:,4].argmax()
    for j,r in enumerate(rows):
        d=np.load(f'in{j}.npz')
        prob=np.load(f'p{j}.npz')
        x,y,u,v=np.rint(np.array(r['args']['box'])*.384).astype(int)
        roi=np.zeros_like(d['A'])
        roi[y:v,x:u]=True
        z=xyz(d)[...,2]
        np.savez_compressed(f'm{j}',A=d['A'],B=cc(prob['B']>=.5),C=cc(roi&np.isfinite(z)&(z>d['surface']+.008)),N=cc(prob['N']>=.5) if prob['N'].size else [])
if mode=='oracle':
    from libero.libero.envs import OffScreenRenderEnv
    from robosuite.utils import camera_utils as cu
    for j,r in enumerate(rows):
        key=r['key']
        task=run('base1',key).parent/'cross14'/str(2000+int(key[1:]))
        env=OffScreenRenderEnv(bddl_file_name=str(task/'task.bddl'),camera_heights=384,camera_widths=384,camera_depths=True)
        env.seed(101)
        env.reset()
        sim=env.sim
        m=sim.model
        cam=read(task/'cameras.json')['far']
        idx=m.camera_name2id('agentview')
        m.cam_pos[idx]=cam['pos']
        m.cam_quat[idx]=cam['quat']
        m.cam_fovy[idx]=cam['fovy']
        if True:
            p=run(r['arm'],key)
            trace=(p/'evaluation/trace.jsonl').read_text().splitlines()
            env.set_init_state(np.load(task/'states.npy')[0])
            sim.forward()
            original=sim.render
            capture=[]
            def hook(*args,**kwargs):
                result=original(*args,**kwargs)
                if kwargs.get('camera_name')=='agentview' and kwargs.get('depth'):
                    capture.append((result,original(width=384,height=384,camera_name='agentview',segmentation=True)[::-1]))
                return result
            for line in trace[:r['step']]:
                record=json.loads(line)
                if record['step']==r['step']:sim.render=hook
                env.step(np.array(record['u']))
            sim.render=original
            assert np.allclose(env.get_sim_state(),record['state'],rtol=0,atol=1e-10)
            kw=dict(width=384,height=384,camera_name='agentview')
            (rgb,depth),seg=capture[-1]
            obj=r['args']['query'].replace(' ','_')+'_1'
            bid=env.env.obj_body_id[obj]
            ids=[i for i in range(m.ngeom) if m.geom_bodyid[i]==bid or (m.body_id2name(m.geom_bodyid[i]) or '').startswith(obj+'_')]
            truth=np.isin(seg[...,1],ids)&(seg[...,0]==5)
            d=np.load(f'in{j}.npz')
            mismatch=np.mean(np.any(rgb[::-1]!=d['rgb'],2))
            dz=np.abs(cu.get_real_depth_map(sim,depth[::-1])-d['z'])
            print('oracle',j,obj,truth.sum(),mismatch,dz.max(),seg.shape)
            np.savez_compressed(f't{j}',truth=truth,pos=sim.data.body_xpos[bid],rgb=rgb[::-1],mismatch=mismatch,dz=dz)
        env.close()
if mode=='score':
    import csv
    from PIL import Image
    out=[]
    gallery=[]
    for j,r in enumerate(rows):
        d=np.load(f'in{j}.npz')
        m=np.load(f'm{j}.npz')
        t=np.load(f't{j}.npz')
        gt=t['truth']
        assert gt.any() and t['mismatch']<.01
        frames=[d['rgb']]
        for name in 'GABC':
            a=gt if name=='G' else m[name]
            im=d['rgb'].copy()
            im[a]=im[a]*.4+np.array([0,153,90])
            frames.append(im)
            if name=='G':continue
            inter=int((a&gt).sum())
            err=np.linalg.norm(np.median(xyz(d)[a,:2],0)-t['pos'][:2])*1000 if a.any() else None
            out.append(dict(j=j,arm=r['arm'],key=r['key'],q=r['args']['query'],method=name,pixels=a.sum(),gt=gt.sum(),intersection=inter,iou=inter/(a|gt).sum(),mm=err,negative=int(m['N'].sum()) if name=='B' and r['step']==10 else ''))
        gallery.append(np.hstack(frames))
    Image.fromarray(np.vstack(gallery)).resize((960,3840)).save('gallery.png')
    with open('scores.csv','w') as f:
        w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
