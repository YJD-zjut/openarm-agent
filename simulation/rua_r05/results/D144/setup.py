"""New development scene preview only, zero model/action commands."""
import json
from pathlib import Path
from PIL import Image
from r03re_probe import Continuous
from r03f_open import config,pins
pins()
body=Continuous(config('R05W',paced=True))
out=Path(__file__).parent
try:
    (out/'source-run.txt').write_text(str(body.run))
    for c in ('agentview','robot0_eye_in_hand'):
        Image.fromarray(body.data[c]).save(out/(c+'.png'))
    (out/'body.json').write_text(json.dumps(dict(steps=int(body.data['steps']),time=float(body.data['time']),
        eef=body.data['eef'].tolist()),indent=2))
finally:body.close()
