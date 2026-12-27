"""Independent read-back from portable archives, no simulation or inference."""
from pathlib import Path
from hashlib import sha256
import json,tarfile
from rua_r07bm.addresses import project
from rua_r07m.panda import opposed

def hashes(p):
    return {k:h for h,k in (line.split(maxsplit=1) for line in p.read_text().splitlines())}

def check():
    assert __debug__
    root=Path('rua_r07b/results')
    old=hashes(Path('rua_r07/results/R07S003/originals.sha256'))
    src='cdb974ebf2ba48babdf5726596147b16/'
    trace=(root/'C.trace.jsonl').read_bytes()
    assert sha256(trace).hexdigest()==old[src+'evaluation/trace.jsonl']
    for tag in ('R07H101','R07H102'):
        d=root/tag
        for name,h in hashes(d/'SHA256SUMS').items():assert sha256((d/name).read_bytes()).hexdigest()==h
        raw=(d/'input.wire').read_bytes()
        wire=json.loads(raw)
        if tag=='R07H101':
            assert sha256(raw).hexdigest()==old[src+'14.wire']
            projected=project(wire,[2,21,32])
        else:
            assert wire==dict(projected,max_tokens=wire['max_tokens'])
        r=json.loads((d/'output.response').read_bytes())
        assert r['usage']['prompt_tokens']+wire['max_tokens']==32760
        print(tag,r['choices'][0]['message']['tool_calls'][0]['function'],r['usage']['total_tokens'])
    for tag,n in [('R07D101',60),('R07D102',34)]:
        d=root/tag
        with tarfile.open(d/'subset.tar.xz') as a:
            h=hashes(d/'originals.sha256')
            files={m.name:a.extractfile(m).read() for m in a}
            assert all(sha256(v).hexdigest()==h[k] for k,v in files.items())
            def rows(suffix):
                x,=[v for k,v in files.items() if k.endswith(suffix)]
                return list(map(json.loads,x.splitlines()))
            assert rows('evaluation/trace.jsonl')[:n]==list(map(json.loads,trace.splitlines()[:n]))
            ops=rows('control/audit.jsonl')
            assert len(ops)==5 and all(o['receipt']['status']=='segment_finished' for o in ops)
            end=[x for x in rows('evaluation/a11.jsonl') if x['terminal']]
            assert len(end)==5
            print(tag,n,ops[-1]['end'],ops[2]['cmd'],ops[-1]['cmd'])
            for x in end[-2:]:
                print(x['action'],x['tcp'][2],opposed(x),x['objects']['19']['clearance'],x['objects']['19']['links'])
if __name__=='__main__':check()
