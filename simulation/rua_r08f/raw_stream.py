"""Independent raw Basalt stream collection shared across closed bodies."""
import json
from pathlib import Path
import subprocess


def reconstruct(sse,raw,row):
    def check(ok,why):
        if not ok:
            raise ValueError(why)
    items=[a[5:].strip() for a in sse.read_bytes().splitlines() if a.startswith(b'data:')]
    check(items and items.pop()==b'[DONE]' and len(items)==row['frames'],'stream end')
    frames=[json.loads(a) for a in items]
    check(all(a['id']==row['response_id'] for a in frames),'source')
    cmd=['/usr/bin/python3','-IB',str(Path(__file__).with_name('collect.py'))]
    result=json.loads(subprocess.check_output(cmd,input=b'['+b','.join(items)+b']'))
    check(result==json.loads(raw.read_bytes()),'reconstruction')
    return result
