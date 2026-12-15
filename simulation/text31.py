"""CPU offline comparison. Same model, prompts and resizing as production worker."""
import os, time, sys, hashlib, json, resource
from pathlib import Path

t = time.perf_counter()
os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
import torch
from transformers import CLIPSegForImageSegmentation, CLIPSegProcessor
from PIL import Image

model = Path(sys.argv[1])
assert (
    hashlib.sha256((model / "model.safetensors").read_bytes()).hexdigest()
    == "d00ca85d6b859f9d07b7cfb8ef26fe9771cb275b34c9368f2ecf603139307f55"
)
torch.set_num_threads(3)
p = CLIPSegProcessor.from_pretrained(model, local_files_only=True)
m = CLIPSegForImageSegmentation.from_pretrained(
    model, local_files_only=True, use_safetensors=True
).eval()
import numpy as np
root=Path('runs')
out=root/'text31'
out.mkdir()
for key in ('P7','J7','P8','J8'):
 d=root/json.loads((root/'QA18f'/key/'run.json').read_text())['run']
 a=json.loads(json.loads((d/'1.response.json').read_text())['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
 img=Image.open(d/(a['snapshot_id']+a['camera']+'.png')).convert('RGB')
 start=time.perf_counter()
 with torch.inference_mode():
    y=m(**p(text=[a['query']],images=[img],return_tensors='pt')).logits
    z=torch.nn.functional.interpolate(y.reshape(1,1,352,352),size=(img.height,img.width),mode='bilinear',align_corners=False).sigmoid()[0,0].numpy()
 print(key,a,time.perf_counter()-start,float(z.max()))
 np.save(out/key,z)
