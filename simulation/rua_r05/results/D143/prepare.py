"""Prepare explicit paths for existing SAM3 probe, no downloads or inference."""
import json,sys,hashlib
from pathlib import Path
from PIL import Image
import numpy as np
here=Path(__file__).parent
packet=here/'r05-frame-225.npz'
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert h(packet)==json.loads((here/'inputs.json').read_text())['packet_sha256']
cases=[]
with np.load(packet) as z:
 for camera in ('agentview','robot0_eye_in_hand'):
  image=here/(camera+'.png')
  assert np.array_equal(np.asarray(Image.open(image)),z[camera])
  cases.append(dict(id=camera,image=str(image.resolve()),image_sha256=h(image),
     queries=['blue cube','yellow rectangular box'],
     source=dict(run='a7ffc51b554c45a5be01bbd308611ceb',step=int(z['step']),
                 sim_s=float(z['time']),camera=camera,scope='recorded RGB only, not object truth')))
manifest=dict(run_id='R05D143',model_directory=str(Path(sys.argv[1]).resolve()),
 weights_sha256='6d06f0a5f84e435071fe6603e61d0b4cc7b40e0d39d487cfd4d67d8cc11cc14a',
 score_threshold=.5,mask_threshold=.5,cases=cases)
out=Path(sys.argv[2])
with out.open('x') as f:json.dump(manifest,f,indent=2)
print(h(out))
