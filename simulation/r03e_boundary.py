"""E03: one isolated proposal at a verified evidence boundary. No dispatch."""
from pathlib import Path
import json,tempfile,time
from r02_pack import restore
from r01_v2_agent import count,usage,send_http,sha

def build(src=Path('r03c_data/D37')):
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        restore(src,p)
        before=json.loads((p/'20.wire').read_bytes())
        after=json.loads((p/'21.wire').read_bytes())
    assert 'tools' not in after
    assert all(after[k]==before[k] for k in ('temperature','model','reasoning_effort','max_tokens'))
    assert after['messages'].pop()==dict(role='user',content='Reporting only. No tools or further actions. Report task status, evidence and uncertainty.')
    prompt=after['messages'][0]
    old='At most 20 responses including final.'
    assert prompt['content'].count(old)==1
    prompt['content']=prompt['content'].replace(old,'One more response is available. You may use tools or finish.')
    after['tools']=before['tools']
    assert any('measured_aperture' in str(m) for m in after['messages'])
    return after

if __name__=='__main__':
    dest=Path('r03e_data/E03')
    wire=build()
    raw=json.dumps(wire).encode()
    audit={'sha256':sha(raw),'source':'D37/21.wire','tools':'D37/20.wire'}
    n=count(wire,audit)
    assert 0<n<=32768-4096
    dest.mkdir()
    meta=dest/'input.json'
    meta.write_text(json.dumps(audit))
    t=time.monotonic()
    status,data=send_http(raw,120)
    (dest/'1.response').write_bytes(data)
    out=json.loads(data)
    assert status==200 and out['model']=='qwen4'
    msg=out['choices'][0]['message']
    result=dict(tokens=usage(n,out),seconds=time.monotonic()-t,response=sha(data),
                requested=[v['function']['name'] for v in msg.get('tool_calls') or []],dispatched=False)
    (dest/'result.json').write_text(json.dumps(result))
    print(result)
