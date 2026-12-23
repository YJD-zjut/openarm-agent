"""Single missing original RGB-D versus actual delivered historical wire images."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image


def main(root):
    out=Path(os.environ['R04_OUTPUT'])
    url='repos/YJD-zjut/openarm-agent/contents/simulation/rua_r05/results/S029/extra/r05-frame-510.npz?ref=28b24f9b'
    raw=subprocess.check_output(['gh','api',url,'-H','Accept: application/vnd.github.raw+json'])
    expected='c5b24106b5ab3bf8372f585d1989ddb66e002b9ed93161c7098072002ecc976c'
    assert hashlib.sha256(raw).hexdigest()==expected and len(raw)==2068718
    (out/'r05-frame-510.npz').write_bytes(raw)
    p=Path(root)/'raw/82a0586f941b40f5b920596fb03d7b9a'
    wire=(p/'66.wire').read_bytes();w=json.loads(wire)
    groups=[m for m in w['messages'] if isinstance(m.get('content'),list)
            and any(c.get('type')=='text' and c.get('text','').startswith(
                'Historical only. Sensor capture; no action snapshot.')for c in m['content'])]
    assert len(groups)==1
    pics=[c for c in groups[0]['content']if c['type']=='image_url']
    assert len(pics)==2
    checks=[]
    with np.load(io.BytesIO(raw),allow_pickle=False)as z:
        for camera,pic in zip(('agentview','robot0_eye_in_hand'),pics):
            png=base64.b64decode(pic['image_url']['url'].split(',',1)[1],validate=True)
            with Image.open(io.BytesIO(png))as im:actual=np.asarray(im)
            original=z[camera]
            assert np.array_equal(actual,original)
            checks.append(dict(camera=camera,shape=list(original.shape),dtype=str(original.dtype),
                               rgb_array_sha256=hashlib.sha256(original.tobytes()).hexdigest(),
                               wire_png_sha256=hashlib.sha256(png).hexdigest(),pixels_exact=True,
                               depth_array_present=camera+'_z' in z,
                               K_present=camera+'_K' in z,T_present=camera+'_T' in z))
        sample_time=float(np.asarray(z['time']).reshape(-1)[0])
        arrays={k:dict(shape=list(z[k].shape),dtype=str(z[k].dtype))for k in z.files}
    call,=json.loads((p/'65.response').read_bytes())['choices'][0]['message']['tool_calls']
    receipt=json.loads(next(m['content']for m in w['messages']if m.get('tool_call_id')==call['id']))
    assert receipt['source']['evidence']=='sha256:'+expected
    assert receipt['source']['step']==510 and receipt['source']['run']==p.name
    assert receipt['source']['sim_s']==sample_time and not receipt['action_snapshot']
    assert sample_time<25.55
    (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',peer_fixed='28b24f9b',
        source_npz_sha256=expected,source_bytes=len(raw),actual_wire_sha256=hashlib.sha256(wire).hexdigest(),
        sample_time_s=sample_time,source=receipt['source'],actual_pixel_checks=checks,array_inventory=arrays,
        model_calls=0,physics_steps=0,
        scope='Exact original newly supplied NPZ and previously recorded66.wire independently decoded; '
        'both RGB arrays pixel-identical. Depth/K/T availability inspected, not independently calibrated '
        'or validated. Historical25.5s capture is not25.55s terminal/new isolation capture or stop proof. '
        'No model understanding, causal benefit, unknown reconciliation or task-score claim. '
        'Original run untouched; NPZ remains one fixed original, not newly generated observation.'),indent=2))
    print('both original510 RGB arrays exactly match delivered66.wire images; historical timing retained')


if __name__=='__main__':main(sys.argv[1])
