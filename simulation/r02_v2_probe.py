"""Offline cross-review only. Run with PYTHONPATH pointing to reviewed Core."""
import hashlib,json,sys
from pathlib import Path
from r02_core_evidence import project
from r02_core_memory import Conditions,body_response_example,freeze,retrieve

def main(root):
    fixture=json.loads(Path('r02_b9.json').read_text())
    raw=(Path(root)/'4.wire').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==fixture['hashes']['4.wire']
    cond=Conditions('Panda.sim','OSC','world')
    rows=fixture['events']
    def qualify(wire):
        record,=project(b'\n'.join(json.dumps(e).encode() for e in rows))['records']
        return body_response_example(record,family='4102',conditions=cond,
                                     feedback_wire=wire,review_ref='probe-only')
    receipt=next(e for e in rows if e['id']==fixture['reference']['receipt'])
    msg,=[json.loads(m['content']) for m in json.loads(raw)['messages']
          if m.get('tool_call_id')==receipt['call_id']]
    assert all(msg[k]==v for k,v in receipt['result'].items())
    print('wire additions',sorted(msg.keys()-receipt['result'].keys()))
    try:
        valid=qualify(raw)
    except ValueError as e:
        print('unaltered rejected:',e)
        # Synthetic positive control only. Never persist this as acquired evidence.
        receipt['result']=msg
        valid=qualify(raw)
    blob=freeze([valid])
    for family,session,expected in [('4102','different',0),('other',valid['session'],0),('other','different',1)]:
        a,_=retrieve(blob,expected_sha256=hashlib.sha256(blob).hexdigest(),
                     family=family,session=session,conditions=cond)
        assert len(a)==expected
    try:
        qualify(raw+b' ')
    except ValueError:
        print('wire mutation rejected')
    else:
        raise AssertionError
    effect=next(e for e in rows if e['kind']=='effect')
    effect['result']['target_minus_actual_world_m'][0]=.1
    try:
        qualify(raw)
    except ValueError:
        print('effect conflict rejected')
    else:
        print('effect conflict passed with caller-provided review')
if __name__=='__main__':
    main(sys.argv[1])
