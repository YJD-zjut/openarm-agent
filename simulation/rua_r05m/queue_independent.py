"""Independent read-only CAP-005 audit; no simulator/model imported or invoked."""
import ast,hashlib,json,os,tempfile,time
from pathlib import Path
from threading import Event
import numpy as np


def main(root):
    root=Path(root); raw=root/'raw/e8981a76687b4fea88a06011d8bed19f'
    source=(root/'duplex.py').read_text();tree=ast.parse(source)
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='review')
    rows=[json.loads(x) for x in next(raw.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()]
    attached={x['call_id']:x for x in rows if x['kind']=='review_attached'}
    returned={x['call_id']:x for x in rows if x['kind']=='review_motion_returned'}
    with np.load(raw/'r05-frame-15.npz',allow_pickle=False) as z:
        capture=int(z['capture_ns']);step=int(z['step'])
        for k in ('agentview','robot0_eye_in_hand'):assert z[k].shape==(384,384,3)
    assert step==15
    windows={k:(attached[k]['started_ns'],returned[k]['returned_ns']) for k in ('first','second')}
    assert windows['first'][1]<windows['second'][0]<capture<windows['second'][1]
    samples=[json.loads(x) for x in (raw/'clock.jsonl').read_text().splitlines()]
    assert len([x for x in samples if x['kind']=='sample' and x['step']>10])==7
    intercept=json.loads(next((raw/'reviews').rglob('intercept.json')).read_text())
    assert intercept['source']['capture_ns']==capture and intercept['source']['step']==step
    assert intercept['source']['run']==raw.name
    assert intercept['source']['evidence']=='sha256:'+hashlib.sha256((raw/'r05-frame-15.npz').read_bytes()).hexdigest()
    checks=[]
    def run_case(name,lower,upper,packet_step=15,ts=None):
        sent=[]
        def read_live(path,run):return dict(step=packet_step,capture_ns=capture if ts is None else ts,run=run)
        def request(folder,wire,info,*args,**kwargs):
            sent.append(info['source']);raise RuntimeError('Monitor before HTTP intercept')
        ns=dict(time=time,json=json,np=np,read_live=read_live,message=lambda frame:{'role':'user','content':'image conversion intentionally stubbed; not a visual-delivery test'},request=request)
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'actual-review-function','exec'),ns)
        done=Event();done.started_ns=lower;done.returned_ns=upper;done.set()
        with tempfile.TemporaryDirectory() as tmp:
            result=ns['review'](raw,Path(tmp)/'review',10,'audit',done)
        return dict(case=name,status=result['status'],intercepted=len(sent),reason=result.get('reason'))
    checks.append(run_case('actual-first',*windows['first']));assert checks[-1]['intercepted']==0 and checks[-1]['status']=='no_new_capture'
    checks.append(run_case('actual-second',*windows['second']));assert checks[-1]['intercepted']==1
    checks.append(run_case('mismatched-step',*windows['second'],packet_step=16));assert checks[-1]['intercepted']==0 and checks[-1]['status']=='error'
    checks.append(run_case('before-call',*windows['second'],ts=windows['second'][0]-1));assert checks[-1]['intercepted']==0
    checks.append(run_case('after-return',*windows['second'],ts=windows['second'][1]+1));assert checks[-1]['intercepted']==0
    for label,ts in [('inclusive-start',windows['second'][0]),('inclusive-end',windows['second'][1])]:
        checks.append(run_case(label,*windows['second'],ts=ts));assert checks[-1]['intercepted']==1
    out=dict(contributor='Monitor',original_source='2a69a436e6beeabd3820ef390ddeae916a88d5e8',archive_sha256=hashlib.sha256((root/'queue.tar.xz').read_bytes()).hexdigest(),source_sha256=hashlib.sha256(source.encode()).hexdigest(),windows=windows,capture_ns=capture,checks=checks,model_calls=0,physical_integrations=0,scope='Actual archived dispatch/return/frame identity independently reconciled. Actual review AST run with pre-HTTP intercept and image converter stub; not model/pixel consumption, concurrency or general clock certification.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
