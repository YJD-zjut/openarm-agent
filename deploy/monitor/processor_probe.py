"""Offline image processor only. No language model weights, no model API."""
from pathlib import Path
import json,sys
from PIL import Image
from transformers import AutoProcessor

processor=AutoProcessor.from_pretrained(sys.argv[1],local_files_only=True)
for f in sorted(Path(sys.argv[2]).glob('*.png')):
    image=Image.open(f)
    x=processor(text=['<|vision_start|><|image_pad|><|vision_end|>'],images=[image],return_tensors='pt')
    grid=x.image_grid_thw[0].tolist()
    n=int((x.input_ids==processor.tokenizer.convert_tokens_to_ids('<|image_pad|>')).sum())
    print(json.dumps(dict(name=f.stem,source=image.size,grid=grid,image_tokens=n,
                          processor=type(processor.image_processor).__name__)))
