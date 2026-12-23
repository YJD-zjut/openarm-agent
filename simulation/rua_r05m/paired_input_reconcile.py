"""Independently compare fixed original paired requests, pixels and responses."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess

from PIL import Image


def main(cache, root, parent):
    root, parent = Path(root) / 'raw/D140-141', Path(parent)
    fixed = 'f638c5fdef8e1037b7a6ddb6823b61bbde14d05b'
    protocol = json.loads(subprocess.check_output(['git', '-c', 'gc.auto=0', '-C', cache,
        'show', fixed + ':simulation/rua_r05/protocol/D140-141.json']))
    original = json.loads((parent / '55.wire').read_bytes())
    pictures = [m['content'] for m in original['messages'] if isinstance(m.get('content'), list)]
    assert len(pictures) == 1
    rows, wires = [], []
    def image_info(parts):
        out = []
        for item in parts:
            if item['type'] != 'image_url':
                continue
            url = item['image_url']['url']
            assert url.startswith('data:image/png;base64,')
            raw = base64.b64decode(url.split(',', 1)[1], validate=True)
            im = Image.open(io.BytesIO(raw)).convert('RGB')
            out.append(dict(png_sha256=hashlib.sha256(raw).hexdigest(),
                            rgb_sha256=hashlib.sha256(im.tobytes()).hexdigest(),
                            size=list(im.size)))
        assert len(out) == 2
        return out
    original_images = image_info(pictures[0])
    for record in protocol:
        tag = record['tag']
        raw = (root / (tag + '.wire')).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == record['sha']
        w = json.loads(raw)
        report = json.loads((root / (tag + '.json')).read_bytes())
        reply_raw = (root / (tag + '.response')).read_bytes()
        assert hashlib.sha256(reply_raw).hexdigest() == report['response_sha']
        reply = json.loads(reply_raw)
        assert {k: report[k] for k in record} == record
        assert w['messages'][:-1] == original['messages']
        assert dict(w, messages=original['messages'], max_tokens=original['max_tokens']) == original
        assert w['max_tokens'] == record['limit'] == 8456
        assert record['prompt'] + record['limit'] <= 32760
        usage = reply['usage']
        assert usage['prompt_tokens'] == record['prompt']
        assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens'] == report['total']
        assert usage['completion_tokens'] < record['limit']
        choice, = reply['choices']
        assert choice['finish_reason'] == report['finish'] == 'tool_calls'
        assert choice['message']['tool_calls'] == report['calls']
        assert choice['message']['content'] == report['text']
        extra = w['messages'][-1]
        assert extra['role'] == 'user'
        frames = image_info(extra['content'])
        if record['mode'] == 'repeat':
            assert extra['content'][1:] == pictures[0][1:]
            assert frames == original_images
        else:
            header = json.loads(extra['content'][0]['text'])
            assert header['step'] == 225 and abs(header['sim_s'] - 11.25) < 1e-10
            assert header['scope'].startswith('Historical capture, not current execution state.')
            assert all(a['rgb_sha256'] != b['rgb_sha256'] for a, b in zip(frames, original_images))
        rows.append(dict(tag=tag, mode=record['mode'], wire_sha256=record['sha'],
            response_sha256=report['response_sha'], header=extra['content'][0]['text'],
            images=frames, usage=usage, calls=report['calls'], finish=choice['finish_reason']))
        wires.append(w)
    assert wires[0]['messages'][:-1] == wires[1]['messages'][:-1]
    assert rows[0]['calls'][0]['function']['name'] == 'observe'
    assert rows[1]['calls'][0]['function']['name'] == 'lower_until_support'
    assert json.loads(rows[1]['calls'][0]['function']['arguments']) == dict(xyz_m=[.1006,.002,.02], yaw_world_rad=0)
    assert sum(r['usage']['total_tokens'] for r in rows) == 48953
    source_manifest = (parent.parent.parent / 'originals.sha256').read_text().splitlines()
    frame_hash = next(line.split()[0] for line in source_manifest if line.endswith('/r05-frame-225.npz'))
    out = dict(contributor='Monitor', peer_fixed=fixed, rows=rows, original_images=original_images,
        original_context_and_tools_preserved=True, appended_frame_pairs=2,
        same_generation_cap=8456, total_tokens=48953, model_calls=0, physical_integrations=0,
        original_frame225_manifest_sha256=frame_hash,
        frame225_original_available=(parent / 'r05-frame-225.npz').is_file(),
        scope='Two actual original requests/responses independently reconciled; repeat pixels exactly original. '
              'New pixel provenance to original225 NPZ remains unverified until original is accessible. '
              'Images, time/source/TCP labels and cache state differ jointly; one draw each with no execution '
              'does not identify image causality, improved perception, inevitable collision or failed recovery. '
              'Unknown original execution is not replayed; no new model/physics.')
    Path(os.environ['R04_OUTPUT'], 'audit.json').write_text(json.dumps(out, indent=2))
    print('paired actual request/response/pixels/budget reconciled; original225 provenance scope retained')


if __name__ == '__main__':
    import sys
    main(*sys.argv[1:])
