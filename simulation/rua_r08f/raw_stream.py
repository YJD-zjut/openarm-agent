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
    if row.get('service_model'):
        check(all(x['model']==row['service_model'] for x in frames),'model')
        if row['separate_usage']:
            last=frames.pop()
            check(last['choices']==[] and last['usage'] and not frames[-1].get('usage')
                  and frames[-1]['choices'][0]['finish_reason'],'usage framing')
            frames[-1]['usage']=last['usage']
            items=[json.dumps(x,allow_nan=False).encode() for x in frames]
    cmd=['/usr/bin/python3','-IB',str(Path(__file__).with_name('collect.py'))]
    result=json.loads(subprocess.check_output(cmd,input=b'['+b','.join(items)+b']'))
    check(result==json.loads(raw.read_bytes()),'reconstruction')
    return result
