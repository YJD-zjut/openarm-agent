"""Offline run inventory. Does not infer task success or supervision eligibility."""
from hashlib import sha256
import json
from pathlib import Path


def inventory(raw):
    raw = Path(raw)
    requests, replies, errors = [], [], []
    for p in sorted(raw.glob('*.wire'),key=lambda p:int(p.stem)):
        requests.append(p.name)
    known_tokens = 0
    unknown_usage = []
    for p in sorted(raw.glob('*.response'),key=lambda p:int(p.stem)):
        r=json.loads(p.read_bytes())
        u=r.get('usage')
        if isinstance(u,dict) and type(u.get('total_tokens')) is int:
            known_tokens+=u['total_tokens']
        else:
            unknown_usage.append(p.name)
        choices=r.get('choices') or []
        replies.append(dict(file=p.name,finish=[x.get('finish_reason') for x in choices]))
        if r.get('error'):
            errors.append(dict(file=p.name,error=r['error']))
    files=[]
    for p in sorted(raw.rglob('*')):
        if p.is_file():
            blob=p.read_bytes()
            files.append(dict(path=p.relative_to(raw).as_posix(),
                              bytes=len(blob),sha256=sha256(blob).hexdigest()))
    return dict(raw_run=raw.name,requests=requests,replies=replies,
                known_tokens=known_tokens,unknown_usage=unknown_usage,errors=errors,
                files=files,source='offline inventory',task_outcome='not evaluated',
                learning_eligibility='not evaluated',
                limitation='Inventory alone does not establish execution completeness or model evidence use')
