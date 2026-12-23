"""Independent exact-source point feedback differential; no physical or model calls."""
import ast,hashlib,json,os,subprocess
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from bridge11 import MetricView
from r01_api import pose

def main(cache,root):
    def blob(ref,name):return subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+name])
    versions={x:blob(x,'simulation/r01_a11.py') for x in ['2edc924b^','2edc924b']};funcs={};hashes={}
    for ref,raw in versions.items():
        hashes[ref]=hashlib.sha256(raw).hexdigest();tree=ast.parse(raw);f=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='point');ns=dict(np=np,MetricView=MetricView,pose=pose,CAMS=('agentview','robot0_eye_in_hand'))
        exec(compile(ast.Module(body=[f],type_ignores=[]),ref+'/point','exec'),ns);funcs[ref]=ns['point']
    oldtree=ast.parse(versions['2edc924b^']);newtree=ast.parse(versions['2edc924b']);count=0
    for n in ast.walk(newtree):
        if isinstance(n,ast.keyword) and n.arg=='world_delta_m' and isinstance(n.value,ast.IfExp):n.value=ast.Constant(value='world vector m; no direct move mode');count+=1
    assert count==1 and ast.dump(oldtree)==ast.dump(newtree)
    oldmix=ast.parse(blob('2edc924b^','simulation/rua_r05/world_delta.py'));newmix=ast.parse(blob('2edc924b','simulation/rua_r05/world_delta.py'))
    cls=next(x for x in newmix.body if isinstance(x,ast.ClassDef));flag=cls.body.pop(0);assert isinstance(flag,ast.Assign) and flag.targets[0].id=='supports_world_delta' and flag.value.value is True
    assert ast.dump(oldmix)==ast.dump(newmix)
    cases=[]
    for camera in ('agentview','robot0_eye_in_hand'):
        for value in (None,False,True,1,'true'):
            data={camera:np.zeros((384,384,3),dtype=np.uint8),camera+'_z':np.ones((384,384)),camera+'_T':np.eye(4),camera+'_K':np.array([[200.,0,192],[0,200,192],[0,0,1]])}
            s=SimpleNamespace(snapshot=dict(state_id='state',snapshot_id='snap',eef=[.1,.2,.3],quat=[1,0,0,0]),arm=SimpleNamespace(data=data),current=lambda:dict(id='state',time=1.),window46=True)
            if value is not None:s.supports_world_delta=value
            args=dict(snapshot_id='snap',camera=camera,x=190,y=190);old=funcs['2edc924b^'](s,args);new=funcs['2edc924b'](s,args)
            desc=new['types']['world_delta_m'];assert ('frame=world_delta' in desc)==(value is True)
            for r in (old,new):np.testing.assert_allclose(np.array(s.snapshot['eef'])+r['world_delta_m'],r['world_m'])
            old['types'].pop('world_delta_m');new['types'].pop('world_delta_m');assert old==new
            s.current=lambda:dict(id='changed',time=2.)
            for f in funcs.values():
                try:f(s,args)
                except ValueError as e:assert str(e)=='stale_snapshot'
                else:raise AssertionError('stale capture accepted')
            cases.append(dict(camera=camera,flag=value,increment_description=value is True,all_measurement_fields_unchanged=True,stale_rejected_both=True))
    p=Path(root)/'raw/ad765c62a0fd4546a9d7c5dd907bcc94';ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()];pre={x['turn']:x['wire'] for x in ledger if x['kind']=='preflight'};selected=[]
    for f in sorted(p.glob('*.wire'),key=lambda f:int(f.stem)):
        sha=hashlib.sha256(f.read_bytes()).hexdigest();assert pre[int(f.stem)]==sha
        w=json.loads(f.read_text());move=next((x['function'] for x in w['tools'] if x['function']['name']=='move'),None)
        enabled=move is not None and 'world_delta' in move['parameters']['properties']['frame']['enum']
        contradictory=sum('world vector m; no direct move mode' in str(x.get('content')) for x in w['messages'] if x['role']=='tool')
        selected.append(dict(turn=int(f.stem),enabled=enabled,contradictory_tool_messages=contradictory,wire_sha256=sha))
    assert any(x['enabled'] and x['contradictory_tool_messages'] for x in selected)
    out=dict(contributor='Monitor',fixed='2edc924bb9c4451e9ab3814ad1ab0f111a6ac963',source_sha256=hashes,whole_source_ast_difference_only_explanation_and_flag=True,synthetic_geometry_cases=cases,original_selected_s022_wires=selected,model_calls=0,physical_integrations=0,scope='Exact original point function differential with real existing MetricView/pose dependencies and synthetic RGB-D, not native control or original whole-run counts. Whole r01_a11 AST unchanged except documented string branch; world_delta mixin unchanged except declaration. Actual selected original wire contradictions confirmed; no assertion contradiction caused model choice or repair improves autonomy.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('fixed point differential and selected actual contradictions independently verified')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
