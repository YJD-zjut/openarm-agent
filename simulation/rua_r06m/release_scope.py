"""Probe fixed H10-CR assertions on copies; compare summary identities against raw receipts."""
import copy
import hashlib
import json
import subprocess
import sys
from .contrast14 import load,OUT,SRC

test=(SRC/'6e5136e3_test_release_contrasts.py').read_bytes()
assert hashlib.sha256(test).hexdigest()=='d88149a36fc5456335acf1654e35919f08a3ab3d5d3b69d588291cb364fb90df'
(OUT/'test_release_contrasts.py').write_bytes(test)
sources={}
def edge(tag,obj):
    row,=obj['rua_r06/results/'+tag]
    return row

def reconcile(tag,row,trial):
    op,=[o for o in trial['ops'] if isinstance(o['cmd'],dict) and o['cmd'].get('grip')==-1 and o['cmd'].get('release_continuity')]
    r=op['receipt']
    assert row['execution']==r['execution'] and row['cmd']==op['cmd'] and row['status']==r['status']
    points=[p for p in trial['points'] if p['key'][0]==r['execution']]
    assert row['samples']==len(points)==25*r['steps']+1
    faults=[p for p in points if p['error']]
    if faults:
        first=faults[0]
        ctx=row['first_fault_context'][1]
        assert first['index']==ctx['sample']==r['first']['sample']
        assert ctx['fault']==r['first']['reason']=='release support lost'
        assert ctx['gap_mm']==round(first['objects']['21']['clearance']*1000,6)
        later=next(p for p in points if p['time']>first['time'] and 1 in p['objects']['21']['links'])
        assert row['later_table_sample_untrusted']['sample']==later['index']
    else:
        assert not row['first_fault_context'] and row['later_table_sample_untrusted'] is None
        assert r['status']=='segment_finished'

trials={}
for tag in ['R06D009','R06D010','R06D011']:
    src=SRC/tag/'edge.json'
    if not src.exists():src=src.with_name('comparison.json')
    dest=OUT/'results'/tag/src.name
    dest.parent.mkdir(parents=True)
    obj=json.loads(src.read_bytes())
    trials[tag]=load(tag)
    reconcile(tag,edge(tag,obj),trials[tag])
    sources[tag]=dest,obj

results={}
for case in ('original','promote','wrong_fault','wrong_execution','wrong_variant','wrong_tail'):
    rejected=[]
    for tag,(dest,base) in sources.items():
        obj=copy.deepcopy(base)
        row=edge(tag,obj)
        if tag=='R06D009':
            if case=='promote':row['status']='segment_finished'
            if case=='wrong_fault':row['first_fault_context'][1]['fault']='unrelated fault'
            if case=='wrong_execution':row['execution']='foreign'
            if case=='wrong_variant':row['cmd'].pop('stabilize_release')
            if case=='wrong_tail':row['later_table_sample_untrusted']['sample']=[6,1]
        try:reconcile(tag,row,trials[tag])
        except AssertionError:rejected.append(tag)
        dest.write_text(json.dumps(obj))
    proc=subprocess.run([sys.executable,'test_release_contrasts.py'],cwd=OUT,capture_output=True,text=True)
    (OUT/(case+'.log')).write_text(proc.stdout+proc.stderr)
    assert 'Ran 3 tests' in proc.stderr and 'ERROR' not in proc.stderr
    results[case]=dict(original_test_passed=proc.returncode==0,raw_check_rejected=rejected)
    assert rejected==([] if case=='original' else ['R06D009'])
for dest,obj in sources.values():dest.write_text(json.dumps(obj))
(OUT/'result.json').write_text(json.dumps(results,indent=2))
print(results)
