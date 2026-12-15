"""Frozen text probes, with labels opened only after all predictions."""
import sys,json,time,hashlib
from pathlib import Path
import torch,numpy as np,transformers
from PIL import Image
from transformers import Sam3Model,Sam3Processor
root=Path(sys.argv[1])
path=root/'input/sam3-71ca477'
frames=root/'results/A34-JmQkCfnE'
if sys.argv[2]=='infer':
 t=time.monotonic()
 torch.manual_seed(101)
 proc=Sam3Processor.from_pretrained(path,local_files_only=True)
 net,info=Sam3Model.from_pretrained(path,local_files_only=True,use_safetensors=True,attn_implementation='eager',dtype=torch.float32,output_loading_info=True)
 Path('loading.json').write_text(json.dumps(info,default=str))
 assert not any(info.get(x) for x in ['missing_keys','mismatched_keys','error_msgs'])
 assert all(k.startswith(('tracker_model.','tracker_neck.')) for k in info.get('unexpected_keys',[]))
 net.eval().cuda()
 print(transformers.__version__,torch.__version__,sum(p.numel() for p in net.parameters()),time.monotonic()-t,flush=True)
 with torch.inference_mode():
    for j in range(65):
        meta=json.loads((frames/f'clip{j%64}.json').read_text())
        cam=meta['camera']
        im=np.load(frames/'setup/a21/simulation/runs/cross14'/meta['case']/(cam+'.npz'))['rgb']
        assert hashlib.sha256(im.tobytes()).hexdigest()==meta['rgb']
        q=meta['query'] if j<64 else 'object'
        start=time.monotonic()
        x=proc(images=Image.fromarray(im),text=q,return_tensors='pt').to('cuda')
        y=net(**x)
        assert all(torch.isfinite(z).all() for z in [y.pred_masks,y.pred_boxes,y.pred_logits])
        a=proc.post_process_instance_segmentation(y,threshold=.5,mask_threshold=.5,target_sizes=[im.shape[:2]])[0]
        masks=a['masks'].bool().cpu().numpy()
        scores=a['scores'].cpu().numpy()
        boxes=a['boxes'].cpu().numpy()
        idx=[int(i) for i in np.argsort(-scores,kind='stable') if masks[i].sum()>=20][:3]
        metaout=dict(j=j,rgb=meta['rgb'],query=q,camera=cam,case=meta['case'],seconds=time.monotonic()-start,peak=torch.cuda.max_memory_allocated(),ids=idx,scores=scores.tolist(),boxes=boxes.tolist(),tokens=x.input_ids.tolist(),processor_hash=hashlib.sha256(x.pixel_values.cpu().numpy().tobytes()).hexdigest())
        np.savez_compressed(f'{j}.npz',masks=masks)
        Path(f'{j}.json').write_text(json.dumps(metaout))
        print(j,q,len(idx),metaout['seconds'],flush=True)
else:
 assert Path('64.json').exists()
 rows=[]
 for j in range(64):
    a=json.loads(Path(f'{j}.json').read_text())
    masks=np.load(f'{j}.npz')['masks']
    q=a['query']
    if q!='banana':
        gt=np.load(frames/'setup/a21/simulation/runs/cross14'/a['case']/(a['camera']+'.truth.npz'))[q]
        a['iou']=[float((masks[i]&gt).sum()/(masks[i]|gt).sum()) for i in a['ids']]
    rows.append(a)
 Path('scores.json').write_text(json.dumps(rows))
