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


def emitted(sse,frame,parent):
    """Offline only. No eval, sandbox or callback for the archived code."""
    from .upstream.stream_parser import IncrementalJsonCodeExtractor, StatementChunk
    d=IncrementalJsonCodeExtractor(0)
    s=''
    parts=[]
    ident=None
    name=''
    n=0
    for line in sse.read_bytes().splitlines():
        if not line.startswith(b'data:'):continue
        n+=1
        delta=json.loads(line[5:])['choices'][0]['delta']
        for tc in delta.get('tool_calls') or []:
            assert tc['index']==0
            if tc.get('id'):
                assert ident is None
                ident=tc['id']
            fn=tc['function']
            name+=fn.get('name','')
            v=fn.get('arguments','')
            if v:
                assert ident==parent and name=='workspace'
                s+=v
                parts.extend(e.code for e in d.feed(v) if isinstance(e,StatementChunk))
        if n==frame:
            return s,parts
    raise AssertionError('absent frame')
