"""Frozen D19 next-decision probe. Only serialized requests, no tools executed."""
import copy,json,sys,tempfile
from pathlib import Path
from r02_pack import restore
from r01_v2_agent import send_http,count,usage,sha
from r03d_plan_memory import annotate

def inputs(src):
    with tempfile.TemporaryDirectory() as t:
        restore(src,Path(t))
        def read(i):return json.loads((Path(t)/f'{i}.wire').read_bytes())
        w=read(19)
        records={}
        for i in range(1,19):
            for m in read(i)['messages']:
                if m['role']!='tool':continue
                r=json.loads(m['content'])
                if r.get('ref') and 'prediction' in r:records[r['ref']]=r
        x=copy.deepcopy(w)
        ms=x['messages']
        snapshot=json.loads(ms[3]['content'][0]['text'])['snapshot']
        ms[2]['content']=annotate(ms[2]['content'],records,snapshot)
        assert ms[2]!=w['messages'][2]
        assert json.dumps(w).encode()==(Path(t)/'19.wire').read_bytes()
        return w,x

if __name__=='__main__':
    root=Path('r03d_data/D21')
    root.mkdir()
    for mode,w in zip(('baseline','retained'),inputs(Path('r03c_data/D19'))):
        raw=json.dumps(w).encode()
        meta={}
        n=count(w,meta)
        assert 0<n<=32768-4096
        meta.update(wire=sha(raw),prompt=n)
        entry=root/(mode+'.json')
        entry.write_text(json.dumps(meta))
        status,b=send_http(raw,75)
        (root/(mode+'.response')).write_bytes(b)
        out=json.loads(b)
        assert status==200 and out['model']=='qwen4'
        meta.update(total=usage(n,out),response=sha(b),status=status)
        entry.write_text(json.dumps(meta))
        print(mode,meta['total'],flush=True)
