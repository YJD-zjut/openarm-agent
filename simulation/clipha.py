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
for line in sys.stdin:
    src,text,dest=json.loads(line)
    img=Image.open(src).convert('RGB')
    with torch.inference_mode():
        y=m(**p(text=[text],images=[img],return_tensors="pt")).logits
        a=torch.nn.functional.interpolate(y.reshape(1,1,352,352),size=(img.height,img.width),
                                          mode="bilinear",align_corners=False)
    np.save(dest,a.sigmoid()[0,0].numpy())
    print('done',flush=True)
