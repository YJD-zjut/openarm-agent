"""Check both original RGB arrays against every accepted R01-07 wire."""
import base64
import io
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image

for name in sys.argv[1:]:
    run = Path(name)
    with np.load(run/'0.npz') as initial:
        for index,line in enumerate((run/'context.jsonl').read_text().splitlines(),1):
            wire = json.loads((run/(json.loads(line)['wire']+'.wire')).read_bytes())
            content = wire['messages'][2]['content']
            assert len(content)==5
            for offset,camera in [(1,'agentview'),(3,'robot0_eye_in_hand')]:
                assert content[offset]['text']==camera
                url = content[offset+1]['image_url']['url']
                image = Image.open(io.BytesIO(base64.b64decode(url.split(',',1)[1],validate=True)))
                assert np.array_equal(image,initial[camera])
            print(name,index,'initial RGB x2 exact',json.loads(content[0]['text'])['body']['steps'])
