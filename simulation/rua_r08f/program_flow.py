"""Shared stream evidence for the two isolated bodies. No actuator imports."""
from hashlib import sha256
import json
from .stream import unique


def checked_prefix(cell):
    """Check PyRUA's decoded *emitted* block against strict wire JSON.

    The only completion allowed for this test is closing a JSON string
    and/or its outer object. It cannot contribute a character to the code.
    Never finalize, close a Python token or guess a missing tool identity.
    """
    d=cell.decoder
    code=''.join(cell.chunks)
    if not code or not (d.code_closed or code.endswith('\n')):
        return None
    tail=('' if d.code_closed else '"')+('' if d.obj_closed else '}')
    try:
        v=json.loads(cell.arguments+tail,object_pairs_hook=unique)
        if (not isinstance(v,dict) or set(v)-{'code','key'} or
                not isinstance(v.get('key',''),str) or v.get('code')!=d.splitter.full_code or
                not v['code'].startswith(code) or d.splitter.emitted_code.rstrip()!=code.rstrip()):
            return None
        code.encode('utf-8')
    except (ValueError,UnicodeError):
        return None
    return v


def statement_source(cell,rid,frame,received_ns):
    return dict(frame=frame,received_ns=received_ns,response_id=rid,statement=cell.started-1,
                wire_sha=sha256(cell.arguments.encode()).hexdigest(),
                statement_sha=sha256(cell.chunks[cell.started-1].encode()).hexdigest())


def verify_binding(prefix,turn,pending,calls,desc):
    c=prefix.cell
    if (turn!=prefix.turn or c is not pending or prefix.rid!=desc['response_id']
            or desc['finish']!='tool_calls' or not calls or calls[0]['id']!=c.cid
            or calls[0]['function']['name']!='workspace'
            or calls[0]['function']['arguments']!=c.arguments):
        raise ValueError('cannot bind committed stream')
    return json.loads(c.arguments,object_pairs_hook=unique)
