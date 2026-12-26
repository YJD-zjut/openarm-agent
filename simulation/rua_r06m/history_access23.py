"""Fixed Scientist seed visibility, historical archive and query controls. No policy or dynamics."""
from .contrast14 import SRC,OUT,load
from hashlib import sha256
import os,json,runpy,sys
from pathlib import Path
from jsonschema import Draft202012Validator

def verified(rel,expected):
    path=SRC/rel
    assert sha256(path.read_bytes()).hexdigest()==expected
    return path
seed=verified('2dbccfce_seed.py','662ac65f32b271c92ea0dec7d8322f83e2327ba8c460752796abf909bfccbed0')
mem=verified('2dbccfce/rua_r05/memory.py','eec91ddc568c9de5fcb0d74b7f51dd7e36a77b78d6ce8a7dc8e1084919fa5dc3')
assets=verified('2dbccfce/rua_r05/assets.py','801c35bb38023b74d74b08f6f43e70a03de860a955de0097bb3bf266358d8ce8')
sys.path.insert(0,str(mem.parent.parent))
module=runpy.run_path(str(seed))
assert Path(sys.modules['rua_r05.memory'].__file__)==mem
assert Path(sys.modules['rua_r05.assets'].__file__)==assets
journal=OUT/'journal.jsonl'
module['seed'](journal)
reader=module['Memory'](journal)
records=reader.query()['results']
assert len(records)==2
report={'series':[],'queries':[]}
schema=None
for item in records:
    row=item['record']
    series=row['provenance']['series']
    runs=[]
    for code in series.split('/'):
        data=load('R06'+code)
        ops=data['ops']
        idx=max(i for i,o in enumerate(ops) if o['action']=='release')
        op=ops[idx]
        prior=ops[idx-1]
        cmd=op['cmd']
        assert cmd['drive_steps']==row['value']['conditions']['drive_steps']
        assert prior['table_phases']['dispatch_table'] is True
        status=op['receipt']['status']
        assert status in ('unknown','segment_finished')
        runs.append(dict(code=code,command=cmd,receipt=status,execution=op['receipt']['execution']))
        if code=='S022':
            wire=json.loads(data['content'][data['run']+'/1.wire'])
            schema,=[v['function'] for v in wire['tools'] if v['function']['name']=='query_memory']
    expected=', '.join('finished' if r['receipt']=='segment_finished' else 'unknown' for r in runs)
    assert expected+'. Unknown' in row['value']['content']
    report['series'].append(dict(name=series,runs=runs))
report['schema_from_S022']=schema
for text in ('','release','RELEASE','open','zero_increment','hand_or_table','supported_open',
             'box','yellow rectangular box','blue cube','gripper','release support lost',
             'release control','release_control','S022','release_continuity'):
    args=dict(text=text,conditions=dict(operation='release',drive_steps=15,object='yellow box'))
    Draft202012Validator(schema['parameters']).validate(args)
    result=reader.query(**args)
    assert result['authority']=='historical experience only'
    found=[]
    for r in result['results']:
        assert r['applicability']==r['learning_eligibility']=='not established'
        found.append(dict(series=r['record']['provenance']['series'],conditions=r['condition_comparison']))
    report['queries'].append(dict(text=text,found=found))
    print(repr(text),len(found),flush=True)
(OUT/'result.json').write_text(json.dumps(report,indent=2))
