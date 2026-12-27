"""Fixed C14 single turn only, local Basalt, no robot or tool execution."""
from hashlib import sha256
from pathlib import Path
import http.client,json,subprocess,sys,time
from harness01.context import compact
from r01_v2_count import count
from r04b_window import room
from rua_r07bm.addresses import project


def run(tag):
    source='cdb974ebf2ba48babdf5726596147b16/14.wire'
    original=(Path('runs')/source).read_bytes()
    hashes={s.split()[1]:s.split()[0] for s in Path('rua_r07/results/R07S003/originals.sha256').read_text().splitlines()}
    assert sha256(original).hexdigest()==hashes[source]
    wire=json.loads(original)
    assert compact(wire)==wire and tag in ['R07H101','R07H102']
    if tag=='R07H102':
        candidate=project(wire,[2,21,32])
        assert candidate!=wire
        wire=candidate
    audit={}
    n=count(dict(wire,max_tokens=4096),audit)
    assert room(n)>=4096
    if tag=='R07H101':
        assert wire['max_tokens']==room(n)
        raw=original
    else:
        raw=json.dumps(dict(wire,max_tokens=room(n))).encode()
    path=Path('runs')/tag
    path.mkdir()
    (path/'pre.json').write_text(json.dumps(dict(source=source,sha256=sha256(raw).hexdigest(),
        code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),count=n,audit=audit)))
    (path/'input.wire').write_bytes(raw)
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=None)
    start=time.monotonic()
    try:
        c.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
        reply=c.getresponse()
        output=reply.read()
        (path/'output.response').write_bytes(output)
        assert reply.status==200
    finally:c.close()
    answer=json.loads(output)
    msg=answer['choices'][0]['message']
    note=dict(wall=time.monotonic()-start,usage=answer['usage'],calls=msg.get('tool_calls'),public=msg.get('content'),sent_to_executor=False)
    (path/'summary.json').write_text(json.dumps(note,indent=2))
    print(tag,n,note)
    assert note['usage']['prompt_tokens']==n

if __name__=='__main__':run(sys.argv[1])
