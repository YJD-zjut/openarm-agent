"""Offline audit of archived RGB-D sample integrity. Never authorizes execution."""
import hashlib
import json
from pathlib import Path
import numpy as np

CAMERAS = ('agentview', 'robot0_eye_in_hand')
FIELDS = tuple(c+s for c in CAMERAS for s in ('', '_z', '_T', '_K'))

def audit(event, arrays):
    if event.get('kind') != 'sample' or not event.get('snapshot_id') or not event.get('obs'):
        raise ValueError('invalid_sample_event')
    state = event.get('state', {})
    if state.get('status') != 'confirmed' or state.get('locked') is not False or not state.get('id'):
        raise ValueError('unconfirmed_state')
    hashes = event.get('hashes', {})
    if set(hashes) != set(FIELDS):
        raise ValueError('incomplete_image_hashes')
    for field in FIELDS:
        x = arrays[field]
        if hashlib.sha256(x.tobytes()).hexdigest() != hashes[field]:
            raise ValueError('array_hash_mismatch')
    if int(arrays['steps']) != state['steps'] or not np.isclose(float(arrays['time']), state['time'], rtol=0, atol=1e-12):
        raise ValueError('sample_state_mismatch')
    for c in CAMERAS:
        if arrays[c].shape != (384,384,3) or arrays[c+'_z'].shape != (384,384) or arrays[c+'_K'].shape != (3,3) or arrays[c+'_T'].shape != (4,4):
            raise ValueError('invalid_calibration_shape')
        if not np.isfinite(arrays[c+'_K']).all() or not np.isfinite(arrays[c+'_T']).all():
            raise ValueError('invalid_calibration')
    return dict(id=event['snapshot_id'], state_id=state['id'], source='rgbd', obs=event['obs'], hashes=dict(hashes), integrity='archive_match_only')

def main():
    from copy import deepcopy
    p=Path('runs/5d23b1bb43304f099659721741968c2f')
    records=[json.loads(x) for x in (p/'69aeca7ecf7c49219fa915a7ef094ffd.jsonl').read_text().splitlines()]
    e=next(x for x in records if x.get('kind')=='sample')
    with np.load(p/'1.npz',allow_pickle=False) as packet:
        arrays={k:packet[k] for k in packet.files}
    result=audit(e,arrays)
    for mode in ('depth','transform','hash','state','clock','missing'):
        q=deepcopy(e); a=dict(arrays)
        if mode=='depth': a['agentview_z']=a['agentview_z'].copy();a['agentview_z'][0,0]+=0.1
        if mode=='transform': a['agentview_T']=a['agentview_T'].copy();a['agentview_T'][0,3]+=0.1
        if mode=='hash': q['hashes']['agentview']='0'*64
        if mode=='state': q['state']['status']='unknown'
        if mode=='clock': q['state']['steps']+=1
        if mode=='missing': del q['hashes']['agentview']
        try: audit(q,a)
        except ValueError: continue
        raise AssertionError(mode)
    print(json.dumps(dict(scene=result,negative_controls=6,scope='integrity not authenticity, visibility or safety'),ensure_ascii=False))
if __name__=='__main__': main()
