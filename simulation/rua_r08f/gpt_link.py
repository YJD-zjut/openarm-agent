"""Single-purpose desktop transport. Only this isolated child reads login secrets.

No server, credentials in args/env/output, redirects or automatic resubmissions.
No controller, model code generation, filesystem tools, or robot imports.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import sys
from urllib.parse import urlsplit

MODEL='gpt-6.3-astra'
BUDGET=32
OUTPUT=4096
ACCOUNTING=131072
TRIALS={'R08OF205':'ordinary','R08OF207':'redirect','R08OF208':'notice','R08OF210':'redirect_short',
        'R08OF213':'shadow','R08OF214':'drift','R08OF215':'depart','R08OF216':'bystander',
        'R08OF218':'reframe','R08OF219':'fast_depart',
        'R08OF233':'moving_pair','R08OF234':'still_pair','R08OF236':'redirect_routed',
        'R08OF242':'flex_north','R08OF246':'recover_pair','R08OF247':'wide_pair',
        'R08OF250':'framed_pair','R08OF316':'redirect_carry','R08OF381':'span_long'}


def check_request(doc):
    if doc.get('model')!=MODEL or doc.get('max_completion_tokens')!=OUTPUT:
        raise ValueError('unregistered model request')
    if doc.get('reasoning_effort') not in ('low','none') or set(doc)-{
            'model','messages','tools','stream','stream_options','max_completion_tokens','reasoning_effort'}:
        raise ValueError('unexpected service options')
    stream=doc.get('stream')
    if type(stream)!=bool or (stream and doc.get('stream_options')!={'include_usage':True}):
        raise ValueError('unexpected usage contract')
    names=[v['function']['name'] for v in doc['tools']]
    if names!=['workspace'] and (stream or names):
        raise ValueError('unregistered tool surface')
    for m in doc['messages']:
        if set(m)-{'role','content','tool_calls','tool_call_id'}:
            raise ValueError('nonpublic message')
        if m['role'] not in ('user','system','assistant','tool'):
            raise ValueError('message role')
        c=m.get('content')
        if isinstance(c,list):
            for v in c:
                if v['type']=='text':
                    continue
                if v['type']!='image_url' or not v['image_url']['url'].startswith('data:image/png;base64,'):
                    raise ValueError('only simulated PNG')
        elif c is not None and not isinstance(c,str):
            raise ValueError('content')
    text=json.dumps(doc,allow_nan=False)
    if any(p in text for p in ('/home/','file://','/mnt/','Authorization: Bearer ')):
        raise ValueError('private material')


def main(turn):
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    import gi
    gi.require_version('Secret','1')
    from gi.repository import Secret
    import requests
    job=Path(os.environ['R04_OUTPUT'])
    if (job.name not in TRIALS or not 0<=turn<BUDGET or
            job.resolve()!=(Path.cwd()/'runs/r08-jobs'/job.name).resolve() or
            not os.environ.get('INVOCATION_ID')):
        raise RuntimeError('worker identity')
    binding=json.loads((job/'binding.json').read_bytes())
    if (binding['tag']!=job.name or binding['fixture']!=TRIALS[job.name]
            or binding['deployment']['id']!=MODEL):
        raise ValueError('wrong trial')
    root=job/'requests'
    raw=(root/f'{turn}.wire').read_bytes()
    header=json.loads((root/f'{turn}.submit').read_bytes())
    if header['sha256']!=sha256(raw).hexdigest() or header['turn']!=turn or not header['submitted']:
        raise ValueError('unbound request')
    req=json.loads(raw)
    check_request(req)
    proxy=urlsplit(os.environ['HTTPS_PROXY'])
    if proxy.hostname not in ('127.0.0.1','localhost','::1') or proxy.username or proxy.password:
        raise ValueError('desktop proxy')
    schema=Secret.Schema.new('org.evorua.LocalAPI',Secret.SchemaFlags.NONE,
                             {'purpose':Secret.SchemaAttributeType.STRING})
    base,key,_=json.loads(Secret.password_lookup_sync(schema,{'purpose':'simulation-model'},None))
    site=urlsplit(base)
    if not (site.scheme=='https' and site.hostname and not site.username and
            not site.password and not site.query and not site.fragment and key and
            key not in base and key.encode() not in raw):
        raise ValueError('credential setup')
    with (root/f'{turn}.delivery').open('x') as record:
        json.dump(dict(sha256=header['sha256'],pid=os.getpid(),invocation=os.environ['INVOCATION_ID']),record)
    with requests.post(base.rstrip('/')+'/chat/completions',data=raw,
            headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},
            stream=True,allow_redirects=False,timeout=(12,200)) as r:
        print(r.status_code,flush=True)
        if r.status_code!=200:
            return
        sink=sys.stdout.buffer
        if req['stream']:
            if 'text/event-stream' not in r.headers.get('Content-type',''):
                raise ValueError('unexpected framing')
            for line in r.iter_lines(chunk_size=1):
                if key.encode() in line:
                    raise ValueError('unexpected credential')
                sink.write(line+b'\n')
                sink.flush()
                if line.strip()==b'data: [DONE]':
                    return
            raise EOFError('unfinished stream')
        if key.encode() in r.content:
            raise ValueError('unexpected credential')
        sink.write(r.content)


if __name__=='__main__':
    try:
        main(int(sys.argv[1]))
    except BaseException as error:
        # Errors cannot send request headers, credential material or endpoint names.
        print('transport',type(error).__name__,file=sys.stderr)
        raise SystemExit(1)
