"""Reconcile actual actor provenance and the two local physical branches."""
from pathlib import Path
import json,gzip
from r03d_place_score import score
from r01_a11_score import SIDE
def check():
    base=Path('r03c_data')
    trace=lambda tag:(base/tag/'evaluation/trace.jsonl').read_bytes().splitlines()
    out={}
    for mode in ('baseline','retained'):
        tag='D22b-'+mode
        p=base/tag
        assert trace(tag)[:47]==trace('D19')[:47]
        cmds=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()))
        msg=json.loads(Path('r03d_data/D21',mode+'.response').read_bytes())['choices'][0]['message']
        call,=msg['tool_calls']
        args=json.loads(call['function']['arguments'])
        assert cmds[2]['cmd']['xyz']==args['xyz_m']
        result=out[mode]=dict(steps=len(trace(tag)),xyz=args['xyz_m'],stop=cmds[-1]['receipt']['first'])
        if mode=='baseline':
            assert result['stop']['part']=='palm'
            continue
        score(tag) # full audit and substeps, no relocation claim
        rows=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
        z=lambda r:r['objects']['19']['xyz'][2]
        z0=z(next(r for r in rows if r['terminal']))
        tail=rows[-301:]
        assert cmds[-1]['receipt']['steps']==12
        assert all({SIDE[i] for i,b,valid in r['fingers'] if b==19 and valid}=={0,1}
                   and not r['objects']['19']['links'] and z(r)-z0>.03 for r in tail)
        result.update(last_12_min_mm=1000*(min(map(z,tail))-z0),final_mm=1000*(z(rows[-1])-z0))
    return out
if __name__=='__main__':print(json.dumps(check(),indent=2))
