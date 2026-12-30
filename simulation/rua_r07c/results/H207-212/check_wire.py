"""Offline exact client input verification. No tokenizer, renderer or network."""
import base64, hashlib, json, lzma
from pathlib import Path

home = Path(__file__).resolve().parent
raw = lzma.decompress((home / 'common.raw.xz').read_bytes())
assert raw.count(b'@IMAGE@') == 1
digests = json.loads((home / 'inputs.json').read_bytes())
assert len(digests) == 6
for i, digest in enumerate(digests, 207):
    png = (home / f'{i}.png').read_bytes()
    url = b'data:image/png;base64,' + base64.b64encode(png)
    wire = raw.replace(b'@IMAGE@', url)
    assert json.loads(wire)['messages'][-1]['content'][1]['image_url']['url'].encode() == url
    assert hashlib.sha256(wire).hexdigest() == digest
    print(i, len(wire), digest)
