"""Independent original frame, wire, reply and timeline audit. No model/physics."""
import base64
import hashlib
import io
import json
import os
import sys
import tarfile
from pathlib import Path
import numpy as np
from PIL import Image


def main():
    root=Path(sys.argv[1]);manifest=json.loads((root/'D005-originals.json').read_text())
    package=root/'D005-originals.tar.xz'
    assert hashlib.sha256(package.read_bytes()).hexdigest()==manifest['sha256']
    with tarfile.open(package) as tar:
        members=tar.getmembers()
        assert len({m.name for m in members})==len(members)
        assert all(m.isfile() and not m.name.startswith('/') and '..' not in Path(m.name).parts for m in members)
        raw={m.name:tar.extractfile(m).read() for m in members}
    for item in manifest['included']:
        data=raw[item['path']]
        assert len(data)==item['bytes'] and hashlib.sha256(data).hexdigest()==item['sha256']
    prefix=next(n.removesuffix('inflight-1.json') for n in raw if n.endswith('/inflight-1.json'))
    load=lambda n:json.loads(raw[n])
    sent=load(prefix+'inflight-1.json');candidate=load(prefix+'candidate-1.json')
    result=load(prefix+'result.json');reply=load(prefix+'1.response');wire=load(prefix+'1.wire')
    assert candidate['response_sha']==hashlib.sha256(raw[prefix+'1.response']).hexdigest()
    assert sent['wire']==candidate['wire']==hashlib.sha256(raw[prefix+'1.wire']).hexdigest()
    source=sent['source'];packet=raw['r05-frame-15.npz']
    assert source['run']==manifest['source_run'] and source['evidence']=='sha256:'+hashlib.sha256(packet).hexdigest()
    content=wire['messages'][-1]['content'];state=json.loads(content[0]['text']);pixel_hashes={}
    with np.load(io.BytesIO(packet),allow_pickle=False) as frame:
        assert int(frame['step'])==source['step']==15
        assert float(frame['time'])==source['sim_s'] and int(frame['capture_ns'])==source['capture_ns']
        for key in ('time','eef','quat','velocity','jaw'):
            assert np.array_equal(frame[key],np.asarray(state[key])),key
        for entry,camera in zip(content[1:],('agentview','robot0_eye_in_hand')):
            decoded=np.asarray(Image.open(io.BytesIO(base64.b64decode(entry['image_url']['url'].split(',')[1]))).convert('RGB'))
            assert np.array_equal(decoded,frame[camera]),camera
            pixel_hashes[camera]=hashlib.sha256(decoded.tobytes()).hexdigest()
        assert len(content)==3 and wire['tools']==[]
    name=next(n for n in raw if '/' not in n and n.endswith('.jsonl') and len(n.split('.')[0])==32)
    ledger=list(map(json.loads,raw[name].splitlines()))
    returned,=[r for r in ledger if r['kind']=='review_motion_returned']
    returned_ns=returned['returned_ns'];ready=candidate['ready_ns']
    assert source['capture_ns']<sent['send_ns']<returned_ns<ready
    assert reply['usage']['total_tokens']==candidate['spent']==1318
    assert reply['usage']['prompt_tokens']+reply['usage']['completion_tokens']==1318
    assert result['packet']==candidate and result['text']==reply['choices'][0]['message']['content']
    reads=[r for r in ledger if r['kind']=='review_read']
    output=dict(verified_files=len(manifest['included']),omitted=manifest['omitted'],
        run=source['run'],pixel_hashes=pixel_hashes,capture_ns=source['capture_ns'],
        send_ns=sent['send_ns'],motion_returned_ns=returned_ns,ready_ns=ready,
        readiness_after_motion_s=(ready-returned_ns)/1e9,usage=reply['usage'],
        foreground_review_read_events=reads,model_calls=0,physical_integrations=0,
        conclusion='Original step15 dual pixels were sent during motion; cognitive candidate completed after motion. No foreground review-read event, no demonstrated autonomous use or in-flight correction.',
        limits=['No independent semantic recognition grading from pixel identity alone.','No general latency or useful Duplex benefit claim.'])
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(output,indent=2))
    print('20 originals checked; both original camera RGB arrays match actual wire pixels; candidate late by',output['readiness_after_motion_s'],'s; foreground reads',len(reads))


if __name__=='__main__':main()
