"""Acquire fixed observed RGB-D; validate supplied images and paired-request pixels."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image


def main(cache, destination, paired):
    dest = Path(destination)
    dest.mkdir(exist_ok=False)
    ref = '417bab1fea6a1d27b5e8aba338f237131619815d'
    prefix = 'simulation/rua_r05/results/D143/'
    files = ('inputs.json', 'r05-frame-225.npz', 'agentview.png', 'robot0_eye_in_hand.png', 'prepare.py', 'evaluate.py', 'README.md')
    hashes = {}
    for name in files:
        data = subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+prefix+name])
        (dest/name).write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    declared = json.loads((dest/'inputs.json').read_bytes())
    assert hashes['r05-frame-225.npz'] == declared['packet_sha256'] == '07b81e775d961e8bdf3c975941fa2a8552d67cc3e93ddd66a8116cf6edd46626'
    w = json.loads((Path(paired)/'raw/D140-141/R05D141.wire').read_bytes())
    images = [x for x in w['messages'][-1]['content'] if x['type']=='image_url']
    cases = []
    with np.load(dest/'r05-frame-225.npz', allow_pickle=False) as z:
        assert int(z['step']) == 225 and abs(float(z['time'])-11.25)<1e-10
        for index, camera in enumerate(('agentview','robot0_eye_in_hand')):
            png = dest/(camera+'.png')
            assert hashes[png.name] == declared['files'][png.name]
            rgb = np.asarray(Image.open(png).convert('RGB'))
            supplied = Image.open(io.BytesIO(base64.b64decode(images[index]['image_url']['url'].split(',',1)[1],validate=True))).convert('RGB')
            assert np.array_equal(rgb,z[camera]) and np.array_equal(rgb,np.asarray(supplied))
            assert z[camera+'_z'].shape == rgb.shape[:2] and z[camera+'_K'].shape==(3,3) and z[camera+'_T'].shape==(4,4)
            cases.append(dict(id=camera,image=camera+'.png',image_sha256=hashes[png.name],
                queries=['blue cube','yellow rectangular box'],source=dict(run='a7ffc51b554c45a5be01bbd308611ceb',
                    step=int(z['step']),sim_s=float(z['time']),camera=camera,scope='recorded RGB only, not object truth'))))
    manifest = dict(run_id='R05D143',seed=101,model_directory='/data/vla/YJD_rua/input/sam3-71ca477',
        weights_sha256='6d06f0a5f84e435071fe6603e61d0b4cc7b40e0d39d487cfd4d67d8cc11cc14a',
        score_threshold=.5,mask_threshold=.5,cases=cases)
    (dest/'sam-manifest.json').write_text(json.dumps(manifest,indent=2))
    result = dict(contributor='Monitor',source_preparer='Scientist',peer_fixed=ref,files=hashes,
        packet_matches_original_S024_manifest=True,original225_pixels_match_both_D141_images=True,
        manifest=manifest,local_probe_seed_required=True,preparer_missing_seed=True,
        seed_adaptation='Explicit101 reused from original Monitor SAM03; no other inference factors changed. Original prepare.py untouched.',
        model_calls=0,physical_integrations=0,
        scope='Original same-source RGB/D/K/T checked; not reliable identity, segmentation, carrying or safe trajectory. Four existing-model forward passes separately preregistered.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(result,indent=2))
    print('original225 RGBD/hash bound, both D141 real pixels verified, explicit fixed-seed manifest prepared')


if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
