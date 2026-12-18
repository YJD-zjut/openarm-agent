"""FS44. Paired report-only probes. No motion source or new observations."""
from pathlib import Path
import tempfile,time,json,sys
from r02_pack import restore
from r03f_evidence import root,events
from r03f_history_effect import keep,from_history
from r01_v2_agent import count,usage,send_http,sha
out=root/'FS44'
order=(('FS41',False),('FS41',True),('FS42',True),('FS42',False))

def build(tag,rich):
    sent={e['wire'] for e in events(tag) if e['kind']=='delivery' and e['accepted_response']}
    records={}
    with tempfile.TemporaryDirectory() as d:
        restore(root/tag,Path(d))
        for turn in range(1,28):
            raw=(Path(d)/f'{turn}.wire').read_bytes()
            assert sha(raw) in sent
            w=json.loads(raw)
            if turn<27:records.update(from_history(w['messages']))
    assert 'tools' not in w and json.dumps(w).encode()==raw
    changed=keep(w,records)
    assert w!=changed
    return json.dumps(changed).encode() if rich else raw

def main(run):
    if run:out.mkdir()
    for tag,rich in order:
        d=out/(tag+('-retain' if rich else '-base'))
        raw=build(tag,rich)
        if run:
            d.mkdir()
            info=dict(source=tag,retain=rich,sha=sha(raw))
            n=count(json.loads(raw),info)
            assert 0<n<=32768-4096
            (d/'input.json').write_text(json.dumps(info))
            start=time.monotonic()
            status,b=send_http(raw,150)
            (d/'raw.response').write_bytes(b)
            v=json.loads(b)
            meta=dict(status=status,seconds=time.monotonic()-start,response=sha(b),tokens=usage(n,v))
            (d/'result.json').write_text(json.dumps(meta))
        info=json.loads((d/'input.json').read_bytes())
        meta=json.loads((d/'result.json').read_bytes())
        b=(d/'raw.response').read_bytes()
        r=json.loads(b)
        assert info['sha']==sha(raw) and sha(b)==meta['response'] and meta['status']==200
        assert r['model']=='qwen4' and usage(info['expected'],r)==meta['tokens']
        c,=r['choices']
        assert c['finish_reason']=='stop' and not c['message'].get('tool_calls')
        print(tag,rich,info['expected'],meta['tokens'],c['message']['content'][:160],flush=True)
if __name__=='__main__':
    if not __debug__ or sys.argv[1] not in ('run','check'):raise RuntimeError('mode')
    main(sys.argv[1]=='run')
