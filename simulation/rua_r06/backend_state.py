"""Read-only local backend cache provenance, without prompts or credentials."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import time
import urllib.request


def probe(runtime):
    runtime=runtime.resolve()
    sys.path.insert(0,str(runtime))
    from serve.engine.vision import Vision
    from PIL import Image
    # Same decoded pixels, two PNG byte encodings: actual deployed normalizer.
    raw=[]
    for compression in (0,9):
        f=io.BytesIO();Image.new('RGB',(16,16),(20,80,140)).save(f,format='PNG',compress_level=compression)
        raw.append(f.getvalue())
    normalized=[Vision.normalize(x) for x in raw]
    assert Image.open(io.BytesIO(raw[0])).tobytes()==Image.open(io.BytesIO(raw[1])).tobytes()
    sources=['serve/service.py','serve/router.py','serve/engine/process.py','serve/engine/vision.py',
             'serve/models/qwen4.py','serve/models/qwen4_encoding.py','serve/chat_template.jinja']
    return dict(source_sha256={n:sha256((runtime/n).read_bytes()).hexdigest() for n in sources},
        png_control=dict(same_pixels=True,raw_lengths=[len(x) for x in raw],
            normalized_unchanged=[x==y for x,y in zip(raw,normalized)],
            source_derived_content_keys=[sha256(x).hexdigest()[:32] for x in normalized],
            scope='Deployed Vision.normalize and _encode_one SHA256[:32] content-key path. Not an end-to-end encoder hit or KV-key experiment.'))


def capture():
    started=time.monotonic_ns()
    with urllib.request.urlopen('http://127.0.0.1:11439/metrics',timeout=5) as response:
        raw=response.read();data=json.loads(raw)
    engine=data['engine'];conv=data['conversation'];live=data['live']
    fields=('model','max_context','context','commit','kv','kv_resident','kv_room','slot_cache',
            'media_cache','conversation_cache_mib','conversation_cache_slots')
    allowed=('parked','bytes','evictions','refused','restored','restored_ms')
    return dict(started_ns=started,returned_ns=time.monotonic_ns(),
        captured_utc=datetime.now(timezone.utc).isoformat(),metrics_response_sha256=sha256(raw).hexdigest(),
        engine={k:engine.get(k) for k in fields},
        last_engine_conversation_report={k:conv.get(k) for k in allowed},
        live={k:live.get(k) for k in ('state','phase','prompt_tokens','generated')},
        scope='Passive /metrics snapshot. Conversation bytes are last engine-reported parked RAM cache, not live GPU KV residency or a per-request peak. kv_room is capacity headroom, kv_resident retained as an uninterpreted engine fact. No cache clear, service restart, model request or settings change. Missing fields remain null. Prompts, request history and credentials omitted.')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('runtime',type=Path);a=p.parse_args()
    print(json.dumps(dict(probe=probe(a.runtime),state=capture()),indent=2,allow_nan=False))
