"""Cross-check the Scientist release summary on original Panda records and altered copies."""
from .contrast14 import OUT,SRC,load
from tempfile import TemporaryDirectory
from pathlib import Path
import json,hashlib,runpy,sys

revision=sys.argv[1] if len(sys.argv)>1 else '9608a5e3'
expected={'204ff4de':'8760ca4035134b582937e865efb5165caec4f90b957c0da0b72fd3c08c5337b2',
          '9608a5e3':'605f5b6a8ff1835d759c913618c0a58e4f847d87273ab8fe3e0107fe43c8f47e',
          'bdec74a9':'f4c80f195d973e2d499bea66164ea463872221995faaa0586a6acc108bea2b38',
          '785121ca':'193fb4b3cb97a4b6b2c3738fc6cbd83f67fdd127f855d0021c1579b929de6975'}
new=revision!='9608a5e3'
module=SRC/(revision+'_release.py')
digest=hashlib.sha256(module.read_bytes()).hexdigest()
assert digest==expected[revision]
summarize=runpy.run_path(str(module))['summarize']

def examine(tag):
    case=load('R06'+tag)
    root=case['run']
    ops=case['ops']
    rel=[x for x in ops if x['action']=='release'][-1]
    receipt=rel['receipt']
    key=receipt['execution']
    points=[x for x in case['points'] if x['key'][0]==key]
    assert len(points)==receipt['steps']*25+1
    terminal=points[-1]
    assert terminal['terminal'] and sum(bool(x['terminal']) for x in points)==1
    assert [x['index'] for x in points[:-1]]==[[i,j] for i in range(1,receipt['steps']+1) for j in range(1,26)]
    def support(x):
        by_pair=any(set(p[2:4])=={1,21} for p in x['pairs'])
        assert by_pair==(1 in x['objects']['21']['links'])
        return by_pair
    def note(x):return dict(index=x['index'],time=x['time'],terminal=x['terminal'],table=support(x),
                            clearance_mm=1000*x['objects']['21']['clearance'],fingers=x['fingers'],error=x['error'])
    faults=[p for p in points if p['error']]
    assert (faults[0]['index'] if faults else None)==(receipt.get('first') or {}).get('sample')
    last_hand=next((x for x in reversed(points) if x['fingers']),None)
    unsupported=[x for x in points if not support(x) and not x['fingers']]
    def test():
        try:return summarize(p)
        except Exception as e:return dict(exception=type(e).__name__)
    with TemporaryDirectory(dir=OUT) as tmp:
        p=Path(tmp)/root
        (p/'control').mkdir(parents=True)
        (p/'evaluation').mkdir()
        for n in ['control/audit.jsonl','evaluation/a11.jsonl']:
            (p/n).write_bytes(case['content'][root+'/'+n])
        original=test()
        assert (original['receipt']['status'] if new else original['receipt_status'])==receipt['status']
        field='terminal_observation' if new else 'last_recorded_state'
        assert original[field]['sample']==terminal['index']
        controls={}
        for name,rows in [('missing_terminal',points[:-1]),
                         ('missing_fingers',points[:-1]+[{k:v for k,v in terminal.items() if k!='fingers'}]),
                         ('stale_appended',points+[points[0]]),
                         ('first_only',points[:1]),('empty_key',points+[dict(terminal,key=[])])]:
            (p/'evaluation/a11.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in rows))
            value=test()
            controls[name]=value.get(field,value)
    if revision=='204ff4de':
        assert controls['missing_fingers']['contact_pairs_empty_observation'] is None
        assert original[field]['contact_pairs_empty_observation']==(terminal['fingers']==[])
        assert controls['first_only']['contact_pairs_empty_observation']==(points[0]['fingers']==[])
        assert original[field]['contact_pairs_empty_is_not_gripper_state']
    if revision in ('785121ca','204ff4de'):
        for obs in [original[field],*controls.values()]:
            assert obs['stability_claim_allowed'] is False
            assert obs['stability_evidence_status']=='not_assessed_by_this_audit'
    return dict(run=root,integrity=case['integrity'],release_count=sum(x['action']=='release' for x in ops),
                execution=key,observed=original,first=note(faults[0]) if faults else None,
                last_hand=note(last_hand) if last_hand else None,terminal=note(terminal),
                without_table_or_fingers=[note(x) for x in unsupported],controls=controls)

if __name__=='__main__':
    rows={}
    for tag in ('S020','D009','D010','D011'):
        r=examine(tag)
        rows[tag]=r
        print(tag,r['observed'].get('receipt_status',r['observed'].get('receipt')),r['terminal'],flush=True)
    (OUT/'result.json').write_text(json.dumps(dict(module_sha256=digest,cases=rows),allow_nan=False))
