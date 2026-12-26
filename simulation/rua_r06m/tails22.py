"""Join compact IO records to controller commands and historical delivery. No full-run claims."""
from .contrast14 import SRC, OUT
from hashlib import sha256
from math import dist
import json

def get(name,h):
    raw=(SRC/name).read_bytes()
    assert sha256(raw).hexdigest()==h
    return json.loads(raw)
old=get('a9b719d9.json','03e8fc809018e2f1d2a5d0b2175012f7b3c530045ddb3b43870c88edc2e877fe')
a=get('76ad24cc_S021.json','9c588458d28a75848dbdf6da8935b71aa8428cfc8b53701e3d2c506f82f111d2')
b=get('76ad24cc_S022.json','6f35af4114e2d931a798cef3fadfd6f0886a8c4056bebe8aa1896918bec9ff87')
report={}
for x in (a,b):
    tail=x['ledger_tail']
    serial=[int(r['id'].split('/')[-1]) for r in tail]
    assert serial==list(range(serial[0],serial[-1]+1))
    ops=x['audit_tail']
    io=x['io_tail']
    assert all(i['end']==j['start'] for i,j in zip(ops,ops[1:]))
    joined=[]
    for op in ops:
        if op['action']=='reset':continue
        key=op['receipt']['execution']
        cmd,=[r for r in io if r.get('command') and r['command'][0][0]==key]
        assert cmd['command'][2]==op['cmd']
        assert op['end']-op['start']==op['receipt']['steps']
        ack,=[r for r in io if 'ready' in r and r['index']==cmd['index']]
        assert cmd['pid']==ack['pid'] and ack['clock']>=cmd['clock']
        joined.append(dict(execution=key,io=cmd['index'],cmd=op['cmd'],status=op['receipt']['status']))
    report[x['tag']]=dict(run=x['run'],joined=joined,ledger_ids=[serial[0],serial[-1]])
t=a['ledger_tail']
assert t[1]['decision']==t[2]['decision']
assert t[2]['id']==t[3]['execution']==t[5]['execution']==t[8]['result']['execution']==a['audit_tail'][-1]['receipt']['execution']
assert t[3]['cmd']==a['audit_tail'][-1]['cmd'] and t[-1]['kind']=='preflight'
report['S021'].update(status=t[8]['result']['status'],terminal=None)
t=b['ledger_tail']
assert t[-8:]==old['ledger_tail'] and b['audit_tail'][-1]==old['release_audit']
common=set(old['source_files'])&set(b['source_files'])
assert len(common)==1 and all(old['source_files'][f]==b['source_files'][f] for f in common)
assert [t[0]['call_id'],t[3]['call_id']]==t[-4]['receipt_ids']
source=t[0]['result']['source']
r=t[3]['result']['record']['receipt']
assert source['run']==b['run'] and source['step']==130
assert r['execution']==old['release_audit']['receipt']['execution'] and r['status']=='unknown'
assert source['capture_ns']<source['received_ns']<=t[0]['wall_ns']<t[-4]['wall_ns']
commands=[r['command'][2] for r in b['io_tail'] if r.get('command')]
report['S022'].update(history_step=source['step'],views=list(source['views']),
    capture_to_read_s=(source['received_ns']-source['capture_ns'])/1e9,
    sim_gap_to_fault_s=old['failure_window'][1]['time']-source['sim_s'],
    nominal_first_two_io_xy_distance_m=dist(*[r['xyz'][:2] for r in commands[:2]]),
    receipt_ids=t[-4]['receipt_ids'],action_snapshot=t[0]['result']['action_snapshot'],
    pixel_delivery_verified=False,actual_object_travel_verified=False,terminal_physical_stop=None)
print(report['S022']['capture_to_read_s'],report['S022']['nominal_first_two_io_xy_distance_m'])
(OUT/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
