"""One image, one text query. No ROS, network, dynamic model or file arguments."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time

os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
from PIL import Image
import torch
from transformers import CLIPSegForImageSegmentation, CLIPSegProcessor

MODEL = Path.home()/'rua-perception/clipseg'
SHA = 'd00ca85d6b859f9d07b7cfb8ef26fe9771cb275b34c9368f2ecf603139307f55'


def main():
    prompt = json.loads(sys.stdin.buffer.readline(4096))
    if not isinstance(prompt,str) or not 0<len(prompt.strip())<=160:
        raise ValueError('invalid_prompt')
    image = Image.open(io.BytesIO(sys.stdin.buffer.read(8_000_000)))
    if image.width*image.height>2_100_000:
        raise ValueError('image_too_large')
    with (MODEL/'model.safetensors').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=SHA:
            raise ValueError('unverified_weights')
    torch.set_num_threads(3)
    processor = CLIPSegProcessor.from_pretrained(MODEL,local_files_only=True)
    model = CLIPSegForImageSegmentation.from_pretrained(MODEL,local_files_only=True,use_safetensors=True).eval()
    start = time.perf_counter()
    with torch.inference_mode():
        inputs = processor(text=[prompt],images=[image.convert('RGB')],return_tensors='pt')
        logits = model(**inputs).logits.reshape(1,1,352,352)
        probs = torch.nn.functional.interpolate(logits,size=(image.height,image.width),
            mode='bilinear',align_corners=False).sigmoid()
    print(json.dumps({'inference_s':time.perf_counter()-start,'weights_sha256':SHA}),flush=True)
    sys.stdout.buffer.write(probs.numpy().astype('<f4').tobytes())


if __name__ == '__main__':
    main()
