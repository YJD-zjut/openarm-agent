"""Monitor, isolated fixed common imports. Only test drivers outside this version."""
import hashlib,json,os,subprocess,sys
from pathlib import Path

root=Path.cwd().parent
out=Path(os.environ['R04_OUTPUT'])
stage=out/'stage'
base='df91ab9377352d0ef85dfb7fe2bb81106ed765a6'
def git(*args):
    return subprocess.check_output(['git','-C',str(root),*args])
def blob(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()

selected=['simulation/rua_r05m/binding_identity.py']+['simulation/rua_r06m/'+name+'.py' for name in
    'axis_scope body_view clip_local_service clip_service_worker continuation cross_view local_bridge local_regions motion_context motion_read motion_review openarm_feed probability_regions reach_band relative_placement semantic_watch space visible_change watch_entry'.split()]
files={}
for row in git('ls-tree','-r',base,'simulation','src','integrations/codex_openarm_mcp','deploy/monitor','config','docs/v25_calibration/TRANSFORMS.json').decode().splitlines():
    info,name=row.split('\t',1)
    if not name.endswith(('.py','.json')) or '/runs/' in name or '/results/' in name:continue
    if not (root/name).is_file():continue
    expect=info.split()[2]
    data=(root/name).read_bytes()
    if blob(data)!=expect:
        if name!='simulation/rua_r06/__main__.py':continue
        data=git('show',base+':'+name)
    assert blob(data)==expect
    dst=stage/name
    dst.parent.mkdir(parents=True,exist_ok=True)
    dst.write_bytes(data)
    files[name]=expect
for f in selected:
    assert files[f]==git('rev-parse','a63b7228:'+f).decode().strip()
sim=stage/'simulation'
(sim/'runs').mkdir()
for run in ['46617b63b7ed49da89f14360ead15b63','aa07a2fa5283444f83fe42083330c817']:
    (sim/'runs'/run).symlink_to(root/'simulation/runs'/run)
drivers={}
for name in ('watch_entry_check','review_checks'):
    f='simulation/rua_r06m/'+name+'.py'
    data=git('show','a63b7228:'+f)
    drivers[f]=blob(data)
    (stage/f).write_bytes(data)
(out/'sources.json').write_text(json.dumps(dict(common=base,drivers=drivers,adopted=selected,files=files),indent=2))
env=dict(os.environ,PYTHONNOUSERSITE='1',PYTHONPATH=os.pathsep.join(map(str,(sim,stage,stage/'src',stage/'integrations/codex_openarm_mcp/src'))))
code="""
import os,sys,runpy,json
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as NS
import study
from rua_r05m import simple_framework
from rua_r06 import body
from rua_r06m import motion_review as mr
from rua_r06m.motion_read import Consumer
from rua_r06m import axis_scope,relative_placement
out=Path(os.environ['R04_OUTPUT'])
stage=Path.cwd().parent
(out/'first').write_text('developer input 0')
(out/'following').write_text('developer input 1')
tested=[]
def client(wire):
    raise AssertionError('must not call policy')
def stub(tag,model,experiment,effort,limit,followup_tasks):
    assert model is experiment.review_client is client and experiment.review_mode=='overlap'
    assert limit is None and len(followup_tasks)==1 and tag==out.name
    cfg,api,task,budget=experiment.setup()
    assert task=='developer input 0' and followup_tasks==['developer input 1']
    assert len(cfg['objects'])==2
    names=[v['function']['name'] for v in experiment.tools_for(NS(ops=[]),api)
            if 'during_motion' in v['function']['parameters']['properties']]
    assert set(names)==experiment.writes
    tested.append(names)
    return names
args=['openarm-continuation',out.name,'--layout','pair','--task-file',str(out/'first'),
    '--followup-task-file',str(out/'following'),'--vlm-port','19151','--semantic-port','19152',
    '--deployment-file','unused','--request-journal','unused','--motion-review','overlap']
with patch.object(study,'run',stub),patch.object(simple_framework,'build_client',return_value=client):
    names=body.main(args)['__name__']
assert names=='__main__' and len(tested)==1
runpy.run_module('rua_r06m.watch_entry_check',run_name='__main__')
os.environ['R04_OUTPUT']=str(out/'controls')
(out/'controls').mkdir()
runpy.run_module('rua_r06m.review_checks',run_name='__main__')
os.environ['R04_OUTPUT']=str(out)

sources=json.loads((out/'sources.json').read_bytes())
imports=set()
for m in tuple(sys.modules.values()):
    if not getattr(m,'__file__',None):continue
    p=Path(m.__file__).resolve()
    if p.is_relative_to(stage):
        name=str(p.relative_to(stage))
        assert name in sources['files'] or name in sources['drivers'],name
        imports.add(name)
    elif p.is_relative_to(Path.home()) and not any(p.is_relative_to(Path(d).resolve()) for d in (sys.prefix,sys.base_prefix)):
        raise AssertionError(str(p))
(out/'imports.json').write_text(json.dumps(sorted(imports),indent=2))
# Exercise only a synthetic completed receipt; fail a secondary output, not the underlier.
class Writer:
    def __init__(self):self.profile='fixture'
    def call(self,s,n,a,e):
        self.result=dict(tool=n,attempt_id='known',operation_number=1,status='completed')
        s.ops.append(self.result)
        return dict(self.result)
class Probe(mr.MotionReview,Writer):
    writes={'write'}
s=NS(stream=NS(reference='ref'),locked=False,watch_views=[],d=NS(time=0),run=out/'fault',ops=[])
s.run.mkdir()
(s.run/'stream.jsonl').touch()
save=mr.save
def inject(path,obj):
    if path.name=='return.json':raise OSError('synthetic secondary archive error')
    save(path,obj)
with patch.object(mr,'save',inject):
    try:Probe(review_client=client).call(s,'write',dict(during_motion=dict(reference='ref',question='?')),{})
    except OSError as err:
        assert str(err)=='synthetic secondary archive error' and len(s.ops)==1
        save(out/'finding.json',dict(synthetic=True,receipt=s.ops[0],exception=str(err),
             escaped_handler=True,common_imports=len(imports),entry=tested[0]))
    else:raise AssertionError('hypothesis falsified')
"""
subprocess.run([sys.executable,'-c',code,sys.argv[1]],env=env,cwd=sim,check=True)
