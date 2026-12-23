"""Original S005 worker packet vs independent physical clocks and model contract."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import numpy as np


def main(archive, manifest):
    metadata=json.loads(manifest.read_bytes())
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==metadata['archive_sha256']
    with tarfile.open(archive)as tar:
        def raw(name):
            value=tar.extractfile(name).read()
            assert hashlib.sha256(value).hexdigest()==metadata['original_sha256'][name]
            return value
        physical=[json.loads(line)for line in raw('evaluation/a11.jsonl').splitlines()]
        with np.load(io.BytesIO(raw('186.npz')),allow_pickle=False)as packet:
            time=float(packet['time']);step=int(packet['steps'])
            eef=packet['eef'].copy()
            hand=json.loads(str(packet['hand']))
            boundary=json.loads(str(packet['boundary']))
            invalid=json.loads(str(packet['contact_invalid']))
        wire419=json.loads(raw('419.wire'))
        move,=[t['function']for t in wire419['tools']if t['function']['name']=='move']
        assert 'world = absolute m' in move['description']
        messages=json.loads(raw('420.wire'))['messages']
        receipts=[json.loads(m['content'])for m in messages if m['role']=='tool']
        feedback,=[r for r in receipts if r.get('receipt',{}).get('execution')==boundary['execution']]
    assert boundary['execution']==metadata['execution']and boundary['status']=='unknown'
    assert time==physical[-1]['time']and step==325 and invalid['index']==[7,19]
    near=[r for r in physical if r['key'][0]==boundary['execution']]
    def compare(point):
        r=min(near,key=lambda r:float(np.linalg.norm(np.asarray(point)-r['tcp'])))
        return dict(closest_index=r['index'],closest_preintegration_time=r['time'],
                    difference_to_closest_m=float(np.linalg.norm(np.asarray(point)-r['tcp'])),
                    packet_time_minus_closest_s=time-r['time'],
                    difference_to_terminal_m=float(np.linalg.norm(np.asarray(point)-physical[-1]['tcp'])))
    eef_match=compare(eef)
    hand_match=compare(hand['site_world_m'])
    assert eef_match['closest_index']==[7,24]and eef_match['difference_to_closest_m']==0
    assert hand_match['closest_index']==[7,25]and hand_match['difference_to_closest_m']==0
    assert feedback['receipt']['status']=='unknown'and feedback['physical_stop']=='not established'
    result=dict(reviewer='Monitor',run='919fc9dc83cd4bb6a9a585d07eebf543',packet='186.npz',
        packet_time=time,packet_steps=step,worker_eef=eef.tolist(),worker_eef_match=eef_match,
        hand_geometry_time=hand['time'],hand_reference_match=hand_match,
        terminal_preintegration_tcp=physical[-1]['tcp'],
        original_move_description=move['description'],delivered_unknown_feedback=feedback,
        model_calls=0,physical_integrations=0,
        scope='Original archived S005 only. Packet clock, cached FK, hand geometry and full-forward terminal samples are separate. No sensor correction, collision-rule change, rescoring, current-version assertion or causal explanation of model failure.')
    (Path(os.environ['R04_OUTPUT'])/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('same packet clock; eef exact substep24 (4 ms prior), hand exact substep25 (2 ms prior)')
    print('eef-to-terminal mm',eef_match['difference_to_terminal_m']*1000,'unknown feedback delivered')


if __name__=='__main__':main(*map(Path,sys.argv[1:]))
