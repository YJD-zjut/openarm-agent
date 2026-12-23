"""Monitor independent offline audit. No Scientist verifier or simulator imports."""
import base64
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import numpy as np
from PIL import Image


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rows(raw):
    return [json.loads(line) for line in raw.splitlines()]


def verify_candidate(packet, wire, response):
    assert packet['wire'] == sha(wire)
    assert packet['response_sha'] == sha(response)
    assert packet['send_ns'] <= packet['response_ns'] <= packet['ready_ns']
    w, r = json.loads(wire), json.loads(response)
    u = r['usage']
    assert packet['spent'] == u['total_tokens'] == u['prompt_tokens']+u['completion_tokens']
    assert u['prompt_tokens'] == packet['audit']['expected']
    assert r['model'] == w['model'] == 'qwen4'
    if packet.get('call'):
        call = r['choices'][0]['message']['tool_calls'][0]
        assert packet['call'] == [call['id'],call['function']['name'],json.loads(call['function']['arguments'])]
    return u['total_tokens']


def main(archive, handoff):
    out = Path(os.environ['R04_OUTPUT'])
    expected = json.loads(handoff.read_bytes())
    assert archive.stat().st_size == expected['size'] and sha(archive.read_bytes()) == expected['sha256']
    content = {}
    with tarfile.open(archive,'r:xz') as tar:
        for entry in tar:
            if entry.isdir(): continue
            name = PurePosixPath(entry.name)
            assert entry.isfile() and not name.is_absolute() and '..' not in name.parts
            assert entry.name not in content
            content[entry.name] = tar.extractfile(entry).read()
    def restored(raw):
        def replace(match):
            key = match[1].decode()
            data = content['runs/'+key+'.b64']
            assert sha(data) == key
            return data
        return re.sub(rb'@R02PNG([0-9a-f]{64})@',replace,raw)
    checked, missing = [], []
    episodes = {}
    for file, raw in list(content.items()):
        if not file.endswith('/files.json'): continue
        prefix = file.rsplit('/',1)[0]+'/'
        for name, digest in json.loads(raw).items():
            src = prefix+name
            data = content.get(src)
            if data is None and name.endswith('.wire'):
                data = restored(content[src+'.refs'])
            if data is None: missing.append(src);continue
            assert sha(data) == digest, src
            content[src] = data
            checked.append(src)
        episodes[prefix.split('/')[1]] = prefix
    assert len(checked) == expected['checked'] and len(missing) == expected['omitted']
    cases = {}
    rejection = []
    for file in sorted(list(content)):
        if not file.startswith('runs/g-attempt-'): continue
        tag = file.split('g-attempt-')[1]
        bind = json.loads(content[file])
        profile = bind['reasoning_effort']
        # Original launcher binding does not contain run ID. The closed ledger
        # names its tag in watch_initial/signal metadata only in some versions.
        matching = []
        for run, prefix in episodes.items():
            cfg = json.loads(content[prefix+'config.json'])
            if cfg.get('tag') == tag: matching.append((run,prefix))
        if not matching:
            run_list = expected['recomputed'][profile]['runs']
            tags = sorted(n.split('g-attempt-')[1] for n in content
                          if n.startswith('runs/g-attempt-') and json.loads(content[n])['reasoning_effort']==profile)
            run = run_list[tags.index(tag)]
            matching = [(run,episodes[run])]
        assert len(matching) == 1
        run, prefix = matching[0]
        ledger_files = [n for n in content if n.startswith(prefix) and re.fullmatch(r'[0-9a-f]{32}\.jsonl',n[len(prefix):])]
        assert len(ledger_files)==1
        ledger = rows(content[ledger_files[0]])
        owner = ledger[0]['id'].rsplit('/',1)[0]
        assert [e['id']for e in ledger]==[owner+'/'+str(i+1)for i in range(len(ledger))]
        assert ledger[-1]['kind']=='end' and not ledger[-1]['locked'] and not ledger[-1]['unknown']
        clock = rows(content[prefix+'clock.jsonl'])
        starts = [e['ns'] for e in clock if e['kind']=='input' and e['step']==11]
        ends = [e for e in clock if e['kind']=='sample' and e['step']==81]
        assert len(starts)==len(ends)==1
        consume, = [e for e in ledger if e['kind']=='watch_consume']
        final_packet = consume['review']['packet']
        requests = []
        pixels = []
        total=0
        for name in sorted(n for n in content if n.startswith(prefix) and re.fullmatch(r'[0-9]+\.wire',n[len(prefix):])):
            epoch=int(name[len(prefix):].split('.')[0])
            packet=json.loads(content[prefix+f'candidate-{epoch}.json'])
            wire=content[name];response=content[prefix+f'{epoch}.response']
            total+=verify_candidate(packet,wire,response)
            w=json.loads(wire)
            assert w['reasoning_effort']==profile and w['messages'][1]['content']==bind['task']
            source=packet['source'];step=source['step']
            assert source['run']==run and step in (10,20)
            name_npz='0.npz' if step==10 else 'frame-20.npz'
            if step==20: assert source['evidence']=='sha256:'+sha(content[prefix+name_npz])
            images=[]
            for message in w['messages']:
                if isinstance(message.get('content'),list):
                    images += [part['image_url']['url'] for part in message['content']if part['type']=='image_url']
            assert len(images)==2
            with np.load(io.BytesIO(content[prefix+name_npz]),allow_pickle=False) as frame:
                for camera, url in zip(('agentview','robot0_eye_in_hand'),images,strict=True):
                    raw=base64.b64decode(url.partition(';base64,')[2],validate=True)
                    with Image.open(io.BytesIO(raw))as image: rgb=np.asarray(image.convert('RGB'))
                    assert np.array_equal(rgb,frame[camera])
                    pixels.append(dict(step=step,camera=camera,rgb_sha256=sha(rgb.tobytes())))
            requests.append(dict(epoch=epoch,source_step=step,send=packet['send_ns'],ready=packet['ready_ns'],call=packet['call']))
            if not rejection:
                for key,value in [('wire','0'*64),('response_sha','0'*64),('ready_ns',0),('spent',-1)]:
                    broken=deepcopy(packet);broken[key]=value
                    try:verify_candidate(broken,wire,response)
                    except AssertionError:rejection.append(key)
                    else:raise AssertionError('negative accepted '+key)
        assert requests[0]['call'][1:] == ['review_at',{'step':20}]
        assert final_packet['call'][1]=='shift_world'
        assert final_packet['source']['step']==20
        assert final_packet['source']['capture_ns']<=final_packet['send_ns']<=final_packet['ready_ns']
        decision, = [e for e in ledger if e['kind']=='decision'and e.get('source')=='self']
        auth, = [e for e in ledger if e['kind']=='authorized'and e['decision']==decision['id']]
        execution, = [e for e in ledger if e['kind']=='execution'and e['decision']==decision['id']]
        dispatch, = [e for e in ledger if e['kind']=='dispatch'and e['execution']==execution['id']]
        delta=final_packet['call'][2]['delta_m']
        assert decision['intent']['call_id']==final_packet['call'][0]
        assert np.allclose(np.subtract(dispatch['cmd']['xyz'],auth['before']['eef']),delta,atol=1e-12,rtol=0)
        assert auth['before']['steps']>=81 and dispatch['wall_ns']>=final_packet['ready_ns']
        physical=rows(content[prefix+'evaluation/a11.jsonl'])
        boundary=[e for e in physical if e['terminal']and e['time']==auth['before']['time']]
        assert len(boundary)==1
        before=boundary[0];after=physical[-1]
        dx=after['objects']['19']['xyz'][0]-before['objects']['19']['xyz'][0]
        scans=rows(content[prefix+'control/audit.jsonl'])
        for segment in scans:
            # Successful grasp segments legitimately retain permitted local
            # contact events. Their presence is not a protection interruption.
            assert not segment['errors']
            assert segment['receipt']['first'] is None
            assert segment['scans']==25*segment['receipt']['steps']
        cases[tag]=dict(run=run,profile=profile,condition=bind['condition'],mode=bind['mode'],
            frozen_code=bind['code'],tokens=total,requests=requests,frames=pixels,
            ready_minus_prefix_s=(final_packet['ready_ns']-ends[0]['ns'])/1e9,
            fresh_capture_within_prefix=starts[0]<=final_packet['source']['capture_ns']<=ends[0]['ns'],
            after_handoff_dx_mm=dx*1000,requested_delta_m=delta,dispatch_execution=execution['id'],
            controller_steps=sum(e['receipt']['steps']for e in scans),
            recorded_contact_events=sum(len(e['events'])for e in scans),
            scan_count=sum(e['scans']for e in scans))
    pairs=[]
    for tag in sorted(k for k,v in cases.items()if v['profile']=='low'):
        low=cases[tag]
        none, = [v for v in cases.values()if v['profile']=='none'and (v['condition'],v['mode'])==(low['condition'],low['mode'])]
        assert low['frames']==none['frames']
        pairs.append(dict(tag=tag,condition=low['condition'],mode=low['mode'],identical_images=True,
                          low_delta=low['requested_delta_m'],none_delta=none['requested_delta_m']))
    result=dict(author='Monitor',scientist_verifier_imported=False,archive_sha256=sha(archive.read_bytes()),
        checked=len(checked),omitted=len(missing),missing=missing,cases=cases,pairs=pairs,negative_controls=rejection,
        scope='Independent original-byte, pixels, local-clock, model-call, dispatch and physical displacement audit. Fixed developer grasp prefix. No new inference or integration. Full XML, other frames and all outside originals not verified. Tag-to-run fallback uses published binding order and is disclosed.')
    (out/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    for k,v in cases.items():print(k,v['tokens'],round(v['ready_minus_prefix_s'],4),round(v['after_handoff_dx_mm'],3))


if __name__=='__main__':main(*map(Path,sys.argv[1:]))
