"""Verify originals and candidate requests without model, template server or sim."""
from pathlib import Path
from hashlib import sha256
import tempfile,tarfile,json
from rua_r05.memory_fork import SOURCE,CONTEXT,build
from rua_r05.workspace import Session
from r01_v2_count import usage
base=Path(__file__).resolve().parent
def load(path):return json.loads(path.read_bytes())
def extract(path,key,root,ledger=False):
    with tarfile.open(path) as f:
        for member in f:
            rel=Path(member.name)
            if len(rel.parts)!=2 or not member.isfile() or rel.parts[0]!=key:continue
            n=rel.name
            if not ((ledger and n.endswith('.jsonl') and len(n)==38) or
                    (not ledger and rel.stem.isdecimal() and rel.suffix in ('.wire','.response'))):continue
            (root/key).mkdir(exist_ok=True)
            with (root/key/n).open('xb') as out:out.write(f.extractfile(member).read())
def actions(response):
    choice,=response['choices']
    parsed=object.__new__(Session).parse_calls(choice,dict(snapshot_id='78113b45e548446e91a59382facbe40e'),spatial=True)
    return [n for _,n,_ in parsed]
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    for key,label in ((SOURCE,'S022'),(CONTEXT,'S023')):
        extract(base/'parents.tar.xz',key,root)
        extract(base.parent/label/'subset.tar.xz',key,root,True)
    print('historical',actions(load(root/CONTEXT/'77.response')))
    total=0
    for (tag,mode,expected),cfg in zip(build(root),load(base/'manifest.json'),strict=True):
        wire=(base/(tag+'.wire')).read_bytes()
        report=load(base/(tag+'.json'))
        response=(base/(tag+'.response')).read_bytes()
        assert tag==cfg['tag'] and mode==cfg['mode']
        assert all(report[k]==v for k,v in cfg.items())
        assert sha256(wire).hexdigest()==cfg['sha'] and sha256(response).hexdigest()==report['response_sha']
        if mode=='empty':assert wire==(root/CONTEXT/'77.wire').read_bytes()
        expected['max_tokens']=cfg['limit']
        assert json.loads(wire)==expected
        obs=json.loads(response)
        assert obs['model']==expected['model']
        assert usage(cfg['prompt'],obs,output_limit=cfg['limit'])==report['total']
        assert obs['choices'][0]['message']['tool_calls']==report['calls']
        total+=report['total']
        print(tag,mode,actions(obs),obs['usage']['completion_tokens'],report['total'])
    print('total',total)
