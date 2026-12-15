"""Local-only model adapter check. No generation, GPU, weight download or training."""
import argparse,base64,hashlib,io,json
from pathlib import Path
from PIL import Image
import torch,transformers as hf


def encode(proc,d,thinking):
    pics=[]
    messages=json.loads(json.dumps(d['messages']))
    for msg in messages:
        for call in msg.get('tool_calls',[]):
            f=call['function']
            if isinstance(f['arguments'],str):
                f['arguments']=json.loads(f['arguments'])
        if isinstance(msg['content'],list):
            for part in msg['content']:
                if part['type']=='image_url':
                    data=part['image_url']['url']
                    assert data.startswith('data:image/')
                    pics.append(Image.open(io.BytesIO(base64.b64decode(data.split(',')[1]))).convert('RGB'))
                    part.clear()
                    part['type']='image'
    prompt=proc.apply_chat_template(messages,tools=d['tools'],add_generation_prompt=True,
                                    tokenize=False,enable_thinking=thinking)
    batch=proc(text=[prompt],images=pics,return_tensors='pt')
    assert len(pics)==len(batch['image_grid_thw']) and len(pics)>=2
    return dict(thinking=thinking,images=len(pics),tokens=batch.input_ids.shape[1],
                digest=hashlib.sha256(batch.input_ids.numpy().tobytes()).hexdigest())


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('request',type=Path)
    ap.add_argument('model',type=Path,nargs='+')
    args=ap.parse_args()
    d=json.loads(args.request.read_text())
    for p in args.model:
        proc=hf.AutoProcessor.from_pretrained(p,local_files_only=True)
        cfg=hf.AutoConfig.from_pretrained(p,local_files_only=True)
        with torch.device('meta'):
            model=hf.AutoModelForImageTextToText.from_config(cfg,attn_implementation='eager')
        index=json.loads((p/'model.safetensors.index.json').read_text())
        print(json.dumps(dict(model=p.name,torch=torch.__version__,transformers=hf.__version__,
              processor=type(proc).__name__,architecture=type(model).__name__,
              parameters=sum(v.numel() for v in model.parameters()),bytes_on_disk=index['metadata']['total_size'],
              inputs=[encode(proc,d,t) for t in (False,True)])),flush=True)
