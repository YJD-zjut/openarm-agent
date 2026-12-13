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
root = Path("runs/clip10")
root.mkdir()
record = dict(load_s=time.perf_counter() - t, images=[])
for d in sorted(Path("runs/detect10").iterdir()):
    x = json.loads((d / "identity.json").read_text())
    img = Image.open(Path("runs") / x["run"] / (x["snapshot"] + "d415.png")).convert(
        "RGB"
    )
    names = ["banana", "apple", "bottle", "scissors"]
    start = time.perf_counter()
    with torch.inference_mode():
        logits = m(
            **p(text=names, images=[img] * 4, padding=True, return_tensors="pt")
        ).logits.reshape(4, 1, 352, 352)
        probs = torch.nn.functional.interpolate(
            logits, size=(img.height, img.width), mode="bilinear", align_corners=False
        ).sigmoid()
    record["images"].append(
        dict(case=d.name, prompts=names, elapsed=time.perf_counter() - start)
    )
    for name, a in zip(names, probs):
        a.numpy().astype("<f4").tofile(root / (d.name + name + ".f32"))
record["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
(root / "timings.json").write_text(json.dumps(record, indent=1))
print(record)
