"""First proposal only. No motion or feedback fabricated."""
import sys,json
from pathlib import Path
from r01_v2_agent import send_http,sha,count,check,usage
from r01_a11 import validate_batch
from r02_joint import XYZ

def run(label):
    root=Path('r02_evidence/J01')
    w=json.loads((root/'E0/1.wire').read_bytes())
    other=json.loads((root/'E3/1.wire').read_bytes())
    assert w['messages'][1]==other['messages'][1]
    assert w['messages'][2]['content'][1:]==other['messages'][2]['content'][1:]
    assert w['tools']==other['tools']
    if label=='history':
        w['messages'][0]=other['messages'][0]
    elif label=='frame':
        w['messages'][0]['content']+='\nCurrent interface reference: '+json.dumps(
            dict(action_frame='world',body='Panda.sim',controller='OSC'),sort_keys=True)
    elif label!='plain':
        raise ValueError
    dest=Path('r02_evidence/J02')/label
    dest.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(w).encode()
    (dest/'1.wire').write_bytes(raw)
    n=count(w)
    check(n,0)
    status,data=send_http(raw,45)
    (dest/'1.response').write_bytes(data)
    out=json.loads(data)
    spent=usage(n,out)
    assert status==200 and out['model']=='qwen4'
    choice,=out['choices']
    calls=validate_batch(choice,{}) if choice['message'].get('tool_calls') else []
    print(label,spent,sha(raw),calls)
if __name__=='__main__':
    run(sys.argv[1])
