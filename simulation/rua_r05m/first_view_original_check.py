"""Read-only supplemental source image provenance against original manifest and ledger."""
import base64,hashlib,json,os,subprocess,tarfile,io
from pathlib import Path

def main(cache,sources,original):
    sources=Path(sources);p=Path(original)/'raw/ad765c62a0fd4546a9d7c5dd907bcc94';ref='6d013181ba240864d66b1493a4e1876be6c1386a'
    raw=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':simulation/rua_r05/results/S022/first-goal-view.tar.xz'])
    name=p.name+'/30.wire'
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        ms=[m for m in t if m.isfile()];assert len(ms)==1 and ms[0].name==name;wire=t.extractfile(ms[0]).read()
    sha=hashlib.sha256(wire).hexdigest();manifest={line[66:]:line[:64] for line in (Path(original)/'originals.sha256').read_text().splitlines()};assert manifest[name]==sha
    ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()];assert next(x['wire'] for x in ledger if x['kind']=='preflight' and x['turn']==30)==sha
    w=json.loads(wire);content=next(m['content'] for m in w['messages'] if isinstance(m.get('content'),list));snapshot=json.loads(content[0]['text'])['snapshot'];assert snapshot['state_id']==next(x['state_id'] for x in ledger if x['kind']=='research_followup') and content[1]['text']=='agentview'
    image=content[2];matched=[]
    for group,nums in [('D123-126',(124,125)),('D127-130',(128,130))]:
        with tarfile.open(sources/(group+'.tar.xz')) as t:
            for n in nums:
                q=json.load(t.extractfile(f'{group}/R05D{n}.wire'));c=q['messages'][2]['content'] if n>=127 else next(m['content'] for m in q['messages'] if isinstance(m.get('content'),list));added=c[2] if n>=127 else c[-1];assert added==image;matched.append(n)
    out=dict(contributor='Monitor',supplement_fixed=ref,archive_sha256=hashlib.sha256(raw).hexdigest(),wire_sha256=sha,snapshot=snapshot,png_sha256=hashlib.sha256(base64.b64decode(image['image_url']['url'].split(',',1)[1])).hexdigest(),matched_probe_numbers=matched,original_manifest_and_preflight_agree=True,task_start_state_binding=True,model_calls=0,physical_integrations=0,scope='Original30 supplemental wire now directly verifies exact historical pixels used in four probes and active-goal start state. Source63/81 still absent, labels and single-sample causal limits unchanged. Does not prove attention, identity recognition or behavioral improvement.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('original30 source and four probe image identities reconciled')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
