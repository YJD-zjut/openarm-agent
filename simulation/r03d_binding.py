"""Post-run only. Preserve legacy object-19 summaries, bind the actual scored object."""
import gzip,hashlib,json,sys
from pathlib import Path
from r01_a11_score import assess
from r03d_task import SCENES

def binding(tag):
    if tag in ('D05','D10','D11','D12'):
        scene={'D11':5100,'D12':5101}.get(tag,4102)
        _,task,kind=SCENES['D03']
    else:
        scene,task,kind=SCENES[tag]
    name={'K1':'19','01':'21'}[kind]
    root=Path('r03c_data')/tag
    old=json.loads(root.with_suffix('.json').read_bytes())
    assert json.loads((root/'config.json').read_bytes())['fixture14']==scene
    assert json.loads((root/'1.wire.refs').read_bytes())['messages'][1]['content']==task
    data=gzip.decompress((root/'a11.jsonl.gz').read_bytes())
    assert hashlib.sha256(data).hexdigest()==json.loads((root/'files.json').read_bytes())['evaluation/a11.jsonl']
    rows=list(map(json.loads,data.splitlines()))
    start=next(i for i,x in enumerate(rows) if x['terminal'] and x['key'][0]=='init')
    rows=rows[start:]
    assert old['target_start']==rows[0]['objects']['19']['xyz'] and old['target_end']==rows[-1]['objects']['19']['xyz']
    if old['t0'] is not None and not (root/'evaluation/extension.json').exists():
        assert assess(rows,name)==old['t0']
    return dict(tag=tag,body=name,task=task,scene=scene,legacy_coordinate_body='19',
                start=rows[0]['objects'][name]['xyz'],end=rows[-1]['objects'][name]['xyz'],
                t0=old['t0'],extension=old['verdict'],first_contact=old['first'])

if __name__=='__main__':print(json.dumps([binding(t) for t in sys.argv[1:]],indent=2))
