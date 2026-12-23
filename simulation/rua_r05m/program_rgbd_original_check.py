"""Independent original55 raw RGB-D and isolated program replay, no physics/model."""
import ast,base64,hashlib,io,json,os,subprocess,sys,tarfile
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from bridge11 import MetricView
from r01_api import pose

def main(cache,archive,terminal):
    out=Path(os.environ['R04_OUTPUT']);ref='67b8997a';prefix='simulation/rua_r05/results/D136/'
    def blob(name):return subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+name])
    raw=Path(archive).read_bytes();assert hashlib.sha256(raw).hexdigest()==blob(prefix+'source55.sha256').decode().split()[0]
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        members=t.getmembers();assert len(members)==3 and {x.name for x in members}=={'55.wire','55.response','22.npz'} and all(x.isfile() for x in members)
        files={m.name:t.extractfile(m).read() for m in members}
    w=json.loads(files['55.wire']);r=json.loads(files['55.response']);ledger=list(map(json.loads,blob(prefix+'preflight55-prefix.jsonl').splitlines()));pre=next(x for x in ledger if x['kind']=='preflight' and x['turn']==55);assert pre['wire']==hashlib.sha256(files['55.wire']).hexdigest()
    content=next(m['content'] for m in w['messages'] if isinstance(m.get('content'),list));obs=json.loads(content[0]['text'])
    with np.load(io.BytesIO(files['22.npz']),allow_pickle=False) as z:data={k:z[k].copy() for k in z.files}
    assert int(data['steps'])==obs['body']['steps'] and float(data['time'])==obs['body']['time']
    image_proofs=[]
    for i,item in enumerate(content):
        if item['type']!='image_url':continue
        camera=content[i-1]['text'];b=base64.b64decode(item['image_url']['url'].split(',',1)[1]);image=np.asarray(Image.open(io.BytesIO(b)).convert('RGB'))
        assert np.array_equal(image,data[camera]);image_proofs.append(dict(camera=camera,shape=list(image.shape),rgb_sha256=hashlib.sha256(image.tobytes()).hexdigest()))
    assert len(image_proofs)==2
    call=r['choices'][0]['message']['tool_calls'][0];assert call['function']['name']=='workspace';code=json.loads(call['function']['arguments'])['code']
    terminal_ledger=list(map(json.loads,(Path(terminal)/'raw/3ea5b5f29dc6457da1ac2da141b94318/47eaf2d4ddcf4327a79a49fb36c40df6.jsonl').read_text().splitlines()));intent=next(x for x in terminal_ledger if x['kind']=='g2_intent' and x['cid']==call['id']);assert intent['args']==json.loads(call['function']['arguments'])
    flags=[x['function']['parameters']['properties']['frame']['enum'] for x in w['tools'] if x['function']['name']=='move'];enabled='world_delta' in flags[0]
    ns=dict(np=np,MetricView=MetricView,pose=pose,CAMS=('agentview','robot0_eye_in_hand'));tree=ast.parse(blob('simulation/r01_a11.py'));fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='point');exec(compile(ast.Module(body=[fn],type_ignores=[]),'fixed-point','exec'),ns)
    s=SimpleNamespace(snapshot=obs['snapshot'],current=lambda:obs['body'],window46=True,arm=SimpleNamespace(data=data),supports_world_delta=enabled)
    for tag,name in [('old','original-child.py'),('candidate',None)]:
        source=blob(prefix+name) if name else blob('simulation/rua_r05/results/D135/candidate-child.py');(out/(tag+'.py')).write_bytes(source)
    result=[]
    for tag in ('old','candidate'):
        p=subprocess.Popen([sys.executable,'-I','-S',str(out/(tag+'.py'))],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        p.stdin.write(json.dumps(dict(code=code,saved={},output_alias=True))+'\n');p.stdin.flush();reads=[]
        while True:
            line=p.stdout.readline()
            if not line:raise RuntimeError(p.stderr.read())
            row=json.loads(line)
            if 'call' not in row:break
            assert row['call']=='surface_point';value=ns['point'](s,row['args']);reads.append(value);p.stdin.write(json.dumps(value)+'\n');p.stdin.flush()
        p.stdin.close();assert p.wait()==0;result.append(dict(candidate=tag=='candidate',source='22.npz',reads=reads,result=row))
    expected=json.loads(blob(prefix+'replay-with-frame.json'))
    (out/'independent-results.json').write_text(json.dumps(result,indent=2))
    differences=[]
    def compare(a,b,path=''):
        if isinstance(a,dict) and isinstance(b,dict):
            for k in set(a)|set(b):compare(a.get(k),b.get(k),path+'/'+str(k))
        elif isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
            for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+'/'+str(i))
        elif a!=b:differences.append(dict(path=path,independent=a,scientist=b))
    compare(result,expected)
    (out/'differences.json').write_text(json.dumps(differences,indent=2))
    assert result[1]['result']==expected[1]['result']
    assert result[0]['reads']==[] and result[0]['result']==dict(error='ValueError: GeneratorExp') and len(result[1]['reads'])==30
    old=json.loads(blob(prefix+'replay.json'));assert result[1]['result']==old[1]['result']
    changed=[]
    for a,b in zip(old[1]['reads'],result[1]['reads']):
        a=json.loads(json.dumps(a));b=json.loads(json.dumps(b));before=a['types'].pop('world_delta_m');after=b['types'].pop('world_delta_m');assert before!=after;changed.append(dict(before=before,after=after))
    # Actual point checks state/time binding and all sampled calibration/depth; no true physical state is synthesized.
    audit=dict(contributor='Monitor',peer_fixed=ref,archive_sha256=hashlib.sha256(raw).hexdigest(),original_files={k:hashlib.sha256(v).hexdigest() for k,v in files.items()},original_wire_preflight_bound=True,actual_response_matches_recorded_intent=True,snapshot=obs['snapshot'],source_steps=int(data['steps']),source_time=float(data['time']),actual_rgb_pixels_equal_npz=image_proofs,world_delta_enabled_by_actual_schema=enabled,results=result,metadata_change_count=len(changed),independent_vs_corrected_differences=differences,model_calls=0,physical_integrations=0,scope='Original55 wire/response/preflight and22 RGB-D now independently verified and point function replayed in isolated child. Candidate30 genuine readonly measurements and numeric program output independently reproduced; no new camera/physics/model. Saved={} is this program replay condition; no access to saved keys in the actual code. Candidate selected points/center remain program criteria, not semantic object identity, grasp pose or behavior benefit.')
    (out/'audit.json').write_text(json.dumps(audit,indent=2));print('original RGBs/depth/time/code and30 readonly geometric calculations independently reproduced')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
