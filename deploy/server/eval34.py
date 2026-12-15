import numpy as np,json,sys,time,hashlib,csv
from pathlib import Path
from PIL import Image
mode=sys.argv[1]
models=Path(sys.argv[2])/'models'
items=[]
for d in sorted(Path('setup/a21/simulation/runs/cross14').iterdir()):
    if not json.loads((d/'source.json').read_text())['valid']:continue
    for cam in ['agentview','robot0_eye_in_hand']:
        for q in ['chocolate pudding','orange juice','basket','banana']:
            items.append((d,cam,q))
assert items
if mode in ['clip','qwen']:
    import torch,transformers
    clip=mode=='clip'
    path=models/('clipseg-a33' if clip else 'Qwen3.5-4B')
    proc=(transformers.CLIPSegProcessor if clip else transformers.AutoProcessor).from_pretrained(path,local_files_only=True)
    cls=transformers.CLIPSegForImageSegmentation if clip else transformers.AutoModelForImageTextToText
    kw={} if clip else dict(dtype=torch.float16,attn_implementation='eager',device_map={'':'cuda'})
    net=cls.from_pretrained(path,local_files_only=True,use_safetensors=True,**kw).eval().cuda()
    print(torch.__version__,transformers.__version__)
    for j,(d,cam,q) in enumerate(items):
        im=Image.fromarray(np.load(d/(cam+'.npz'))['rgb'])
        start=time.monotonic()
        with torch.inference_mode():
            if clip:
                x=proc(text=[q],images=[im],padding=True,return_tensors='pt').to('cuda')
                y=net(**x).logits
                prob=torch.nn.functional.interpolate(y.reshape(1,1,352,352),(384,384),mode='bilinear',align_corners=False).sigmoid().cpu().numpy()[0,0]
                np.save(f'{j}.npy',prob)
                result=dict(max=float(prob.max()))
            else:
                prompt='Locate '+q+' in this image. Return only JSON with a tight bounding box {"box":[xmin,ymin,xmax,ymax]} normalized to 0..1000, or {"box":null} if not visible.'
                msg=[dict(role='user',content=[dict(type='image'),dict(type='text',text=prompt)])]
                text=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                x=proc(text=[text],images=[im],return_tensors='pt').to('cuda')
                x['pixel_values']=x.pixel_values.half()
                y=net.generate(**x,max_new_tokens=128,do_sample=False)[0,x.input_ids.shape[1]:]
                result=dict(prompt=text,raw=proc.decode(y,skip_special_tokens=True),tokens=[x.input_ids.shape[1],len(y)])
        result.update(id=j,case=d.name,camera=cam,query=q,seconds=time.monotonic()-start,rgb=hashlib.sha256(im.tobytes()).hexdigest(),input=hashlib.sha256(x.pixel_values.cpu().numpy().tobytes()).hexdigest())
        Path(f'{mode}{j}.json').write_text(json.dumps(result))
        print(j,result['seconds'])
    print('peak',torch.cuda.max_memory_allocated())
def components(m):
    n,l,s,_=cv2.connectedComponentsWithStats(m.astype('uint8'))
    return [l==i for i in sorted(range(1,n),key=lambda i:-s[i,4]) if s[i,4]>=20][:3]
rows=[]
for j,(d,cam,q) in enumerate(items):
    if mode in ('masks','native'):
        import cv2
        cv2.setRNGSeed(101)
        data=np.load(d/(cam+'.npz'))
        a,b=[json.loads(Path(f'{k}{j}.json').read_text()) for k in ('clip','qwen')]
        assert a['rgb']==b['rgb']==hashlib.sha256(data['rgb'].tobytes()).hexdigest()
        masks=dict(B=components(np.load(f'{j}.npy')>=.5),A=[],C=[])
        try:
            obj=json.loads(b['raw'].strip().removeprefix('```json').removesuffix('```'))
            if mode=='native':
                if isinstance(obj,list):
                    assert len(obj)<=1
                    obj=obj[0] if obj else {'box':None}
                box=obj['box'] if 'box' in obj else obj['bbox_2d']
            else:box=obj['box']
            if box is not None:
                assert len(box)==4 and all(0<=r<=1000 for r in box)
                x,y,u,v=np.rint(np.array(box)*.384).astype(int)
                assert x<u and y<v and (u-x)*(v-y)<384**2
                roi=np.zeros((384,384),np.uint8)
                roi[y:v,x:u]=1
                yy,xx=np.indices(roi.shape)
                pts=np.stack((xx,yy,np.ones_like(xx)),2)@np.linalg.inv(data['K']).T*data['z'][...,None]
                z=pts@data['T'][2,:3]+data['T'][2,3]
                masks['C']=components(roi.astype(bool)&np.isfinite(z)&(z>.008))[:1]
                cv2.grabCut(data['rgb'],roi,(x,y,u-x,v-y),None,None,4,cv2.GC_INIT_WITH_RECT)
                masks['A']=components(roi%2)[:1]
        except Exception as exc:print('invalid',j,repr(exc))
        np.savez_compressed(f'm{j}',**masks)
    if mode=='score':
        gt=np.load(d/(cam+'.truth.npz'))[q] if q!='banana' else np.zeros((384,384),bool)
        for k,m in np.load(f'm{j}.npz').items():
            scores=[float((a&gt).sum()/(a|gt).sum()) for a in m]
            rows.append([j,d.name,cam,q,k,gt.sum(),len(m),scores[0] if scores else 0,max(scores or [0])])
if mode=='score':
    with open('scores.csv','w') as f:
        w=csv.writer(f);w.writerow('j case cam q method pixels n top best'.split());w.writerows(rows)
