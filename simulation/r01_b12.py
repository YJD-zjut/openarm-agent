"""B12 paired offline next action, no dispatch. B11/6 and B9/7, AB/BA.
Score requested world dz or tool choice. No physical or correctness label.
"""
import json
import sys
import time
from pathlib import Path
from scipy.spatial.transform import Rotation
from r01_v2_agent import sha, count, usage, send_http

root = Path('../../R01/b12')
cases = [('54e726d85c87469397d6b88636dcb3bd',6,'AB'),
         ('5ea0ab19634d4fcf8cc45fe383fcaa34',7,'BA')]

def prepare():
    root.mkdir(exist_ok=True)
    assert not (root/"freeze.json").exists()
    rows = []
    for run, turn, order in cases:
        raw = (Path('runs')/run/f'{turn}.wire').read_bytes()
        w = json.loads(raw)
        old = None
        for msg in w['messages']:
            if msg['role'] != 'tool':
                continue
            fb = json.loads(msg['content'])
            if old is not None and fb.get("status") == "motion_completed":
                assert old is not None
                delta = [x-y for x,y in zip(fb['body']['eef'],old['eef'])]
                edit = msg
                enriched = dict(fb,measured_world_delta_m=delta)
            if 'body' in fb:
                old = fb['body']
        edit['content'] = json.dumps(enriched)
        for group in order:
            data = raw if group=='A' else json.dumps(w).encode()
            name = f'{turn}{group}'
            (root/(name+'.wire')).write_bytes(data)
            n = count(json.loads(data))
            assert 0<n<=32768-4096
            rows.append(dict(name=name,run=run,sha=sha(data),n=n,delta=delta,body=old))
    (root/'freeze.json').write_text(json.dumps(rows,indent=2))
    print([(r['name'],r['n'],r['delta'][2]) for r in rows])

def run_once():
    (root/'started').touch(exist_ok=False)
    for r in json.loads((root/'freeze.json').read_bytes()):
        data = (root/(r['name']+'.wire')).read_bytes()
        assert sha(data)==r['sha']
        start = time.monotonic()
        status,b = send_http(data,75)
        (root/(r['name']+'.response')).write_bytes(b)
        out = json.loads(b)
        assert status==200 and out['model']=='qwen4'
        row = dict(name=r['name'],seconds=time.monotonic()-start,tokens=usage(r['n'],out))
        for c in out['choices'][0]['message'].get('tool_calls') or []:
            f = c['function']
            row['tool'] = f['name']
            if f['name']=='move':
                a = json.loads(f['arguments'])
                z = a['xyz_m']
                row['dz'] = z[2]-r['body']['eef'][2] if a['frame']=='world' else Rotation.from_quat(r['body']['quat']).apply(z)[2]
        with (root/'results.jsonl').open('a') as log:
            print(json.dumps(row),file=log)
        print(row,flush=True)

if __name__=='__main__':
    {'prepare':prepare,'run':run_once}[sys.argv[1]]()
