"""Collect terminal SAM originals; cross-check remote hashes and every hypothesis."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile

import numpy as np


def main(destination):
    out=Path(os.environ['R04_OUTPUT']);dest=Path(destination);dest.mkdir(exist_ok=False)
    remote='/data/vla/YJD_rua/experiments-lite/R05M-M01-SAM11'
    ssh=['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','-o','ConnectTimeout=15','evorua']
    code="""import hashlib,json,os
from pathlib import Path
p=Path('/data/vla/YJD_rua/experiments-lite/R05M-M01-SAM11')
assert p.joinpath('exit').read_text().split()[-1]=='0'
progress=json.loads(p.joinpath('output/progress.json').read_text())
assert progress['stage']=='complete' and len(set(progress['completed']))==4
names=['request.json','start','exit','log','run.sh','gpu-before.csv','gpu-after.csv']
names+=sorted(str(f.relative_to(p)) for f in p.joinpath('output').iterdir() if f.is_file())
print(json.dumps(dict(files={n:hashlib.sha256(p.joinpath(n).read_bytes()).hexdigest() for n in names},worker_pid=progress['pid'],worker_present=os.path.exists('/proc/'+str(progress['pid'])))))
"""
    raw=subprocess.check_output([*ssh,"/data/vla/YJD_rua/envs/vlm-s9/bin/python -"],input=code.encode())
    inventory=json.loads(raw);(dest/'remote-inventory.json').write_bytes(raw)
    # Only registered fixed paths; never shell-interpolate remote arbitrary filenames.
    packet=subprocess.check_output([*ssh,'tar -C '+remote+' -cf - output request.json start exit log run.sh gpu-before.csv gpu-after.csv'])
    (dest/'originals.tar').write_bytes(packet)
    with tarfile.open(fileobj=io.BytesIO(packet)) as t:
        members=t.getmembers();names=[m.name for m in members if m.isfile()]
        assert len(names)==len(set(names)) and set(names)==set(inventory['files'])
        for m in members:
            assert m.isfile() or m.isdir()
            assert not m.name.startswith('/') and '..' not in Path(m.name).parts
            if m.isfile():assert hashlib.sha256(t.extractfile(m).read()).hexdigest()==inventory['files'][m.name]
        t.extractall(dest/'raw')
    p=dest/'raw';progress=json.loads((p/'output/progress.json').read_bytes())
    rows=[]
    for camera in ('agentview','robot0_eye_in_hand'):
        for i,query in enumerate(('blue cube','yellow rectangular box')):
            prefix=p/'output'/f'{camera}-{i}'
            meta=json.loads(prefix.with_suffix('.json').read_bytes())
            assert meta['request_id']==f'R05D143/{camera}/{i}' and meta['query']==query
            assert meta['physical_identity'] is None and meta['grasp_authorized'] is False
            with np.load(prefix.with_suffix('.npz'),allow_pickle=False) as z:masks=z['masks']
            assert masks.dtype==bool and masks.shape==(meta['instances'],384,384)
            assert hashlib.sha256(masks.tobytes()).hexdigest()==meta['mask_array_sha256']
            assert [int(m.sum()) for m in masks]==meta['pixels']
            assert len(meta['scores'])==len(meta['boxes_xyxy'])==len(masks)
            rows.append(meta)
    assert set(progress['completed'])=={x['request_id'] for x in rows}
    result=dict(contributor='Monitor',input_preparer='Scientist',remote=remote,rows=rows,
        remote_inventory=inventory,remote_terminal= (p/'exit').read_text().strip(),
        total_forward_s=sum(r['inference_s'] for r in rows),segmentation_forward_passes=4,
        language_requests=0,physical_integrations=0,all_candidates_preserved=True,
        scope='Four frozen existing-model offline segmentation queries, exact remote/local originals. '
              'Masks are estimates, not instance truth, observed complete shape, physical carrying or motion permission. '
              'No candidate selection, no source task score changes and no automatic retries.')
    (out/'audit.json').write_text(json.dumps(result,indent=2));print('four terminal SAM3 queries and all raw candidates independently collected and hash checked')


if __name__=='__main__':
    import sys
    main(sys.argv[1])
