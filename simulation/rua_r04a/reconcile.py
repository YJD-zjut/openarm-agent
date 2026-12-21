"""Offline delivery evidence. Does not resume or re-inject generated actions."""
from pathlib import Path
import json
from rua_r04a.failure import terminal

def read(p):
    return json.loads(p.read_bytes())

def catalog(server):
    index={}
    for f in server.glob('*.wire'):
        key=read(f)['client_request_id']
        if not isinstance(key,str) or not key or key in index:
            raise ValueError('ambiguous_client')
        index[key]=f
    return index

def classify(index,request,local):
    key=local['client_request_id']
    f=index.get(key)
    if f is None:return 'no_record'
    if read(f)!=dict(request,client_request_id=key):return 'wire_mismatch'
    received=local.get('delivery')=='reply_received'
    path=f.with_suffix('.response')
    if not path.exists():return 'reply_missing' if received else 'pending_unknown'
    record=read(path)
    if record.get('client_request_id')!=key or record.get('bridge_request_id')!=f.stem:
        return 'identity_unbound'
    if received and dict(record,delivery='reply_received')!=local:return 'reply_mismatch'
    if terminal(record):outcome='service_failure'
    elif record.get('choices') and not record.get('error'):outcome='model_reply'
    else:outcome='other'
    return ('received_' if received else 'server_only_')+outcome
