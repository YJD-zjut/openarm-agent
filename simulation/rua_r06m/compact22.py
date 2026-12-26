"""Scope-limited evidence audit. A source-file digest list is not original content."""
import sys,json,hashlib
from pathlib import Path
from math import dist,isclose
from .contrast14 import OUT,SRC

p=Path(sys.argv[1]) if len(sys.argv)>1 else SRC/'a9b719d9.json'
checksum=hashlib.sha256(p.read_bytes()).hexdigest()
assert checksum=='03e8fc809018e2f1d2a5d0b2175012f7b3c530045ddb3b43870c88edc2e877fe'
x=json.loads(p.read_bytes())
a=x['release_audit'];r=a['receipt'];w=x['failure_window'];ledger=x['ledger_tail']
assert x['run']=='c45806a89bd1403b9e0641bcb981488d'
assert a['action']=='release' and a['end']-a['start']==r['steps']==6
assert r['status']=='unknown' and r['stop_confirmed'] is None
assert a['cmd']['release_continuity']=='hand_or_table'
assert [f['index'] for f in w]==[[6,k] for k in [14,15,16,17,18,21,26]]
fault=w[1]
assert r['first']['sample']==fault['index'] and fault['error']==r['first']['reason']=='release support lost'
assert not w[0]['error'] and w[0]['facts']['opposed_recent']
base=r['execution'].split('/')[0]
assert [f['id'] for f in ledger]==[base+'/'+str(i) for i in range(640,648)]
assert all(u['wall_ns']<=v['wall_ns'] for u,v in zip(ledger,ledger[1:]))
pre,delivery,charge,answer,end=ledger[-5:]
assert pre['wire']==delivery['wire'] and delivery['accepted_response']
assert pre['turn']==charge['turn']==answer['turn']==40 and end['locked'] and end['unknown']
assert 'step 130' in answer['text'] and '6.50 s' in answer['text']
assert 'still occupied' in answer['text'] and 'live hand state after step 130 is unknown' in answer['text']
obj,={b for f in w for _,b,_ in f['fingers']}
def o(f):return f['objects'][str(obj)]
rows=[]
for f in w:
    inv=f['contact_invalid_since']
    if f!=w[0]:
        assert inv['operation'][0]==r['execution'] and inv['index']==fault['index']
    assert isclose(f['time']-fault['time'],.002*(f['index'][1]-15),abs_tol=1e-9)
    rows.append(dict(sample=f['index'],delta_ms=round((f['time']-fault['time'])*1000),
                     pad_geoms=sorted({g for g,b,valid in f['fingers'] if valid and b==obj}),
                     table_link=1 in o(f)['links'],clearance_um=1e6*o(f)['clearance'],
                     contact_invalid=bool(inv),guard_facts=f['facts']))
assert [row['pad_geoms'] for row in rows]==[[15,17],[15],[],[17],[17],[],[]]
assert [row['table_link'] for row in rows]==[False,False,True,True,True,True,True]
assert rows[1]['clearance_um']<1 and rows[1]['clearance_um']>0
report=dict(input_sha256=checksum,run=x['run'],execution=r['execution'],receipt=r,
            observed_body=obj,selected_samples=rows,
            peak_sampled_displacement_from_fault_mm=max(1000*dist(o(f)['xyz'],o(fault)['xyz']) for f in w[1:]),
            final_answer_turn=answer['turn'],response_inventory=x['response_files'],
            matching_response_name=str(answer['turn'])+'.response' in x['response_files'],
            quoted_history_to_fault_ms=round((fault['time']-6.50)*1000),
            verified_source_file_bytes=0,original_model_delivery_verified=False,
            scope='Selected rows only. No verified hold, stable release, stop, task success or policy fault.')
(OUT/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
print(obj,rows[1],report['peak_sampled_displacement_from_fault_mm'],report['quoted_history_to_fault_ms'])
