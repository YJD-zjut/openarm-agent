"""Selective common-base import and service witness. No changes to integration."""
from pathlib import Path
import hashlib,json,os,subprocess,sys
root=Path.cwd().parent
out=Path(os.environ['R04_OUTPUT'])
stage=out/'stage'
base='e395f054d8bf444e52df5c8b9a8719f5ef5442b9'
def git(*args):
    return subprocess.check_output(['git','-C',str(root),*args])
head=git('rev-parse','HEAD').decode().strip()
files={}
for name in git('ls-tree','-r',base,'simulation','src','integrations/codex_openarm_mcp','deploy/monitor','config','docs/v25_calibration/TRANSFORMS.json').decode().splitlines():
    info,path=name.split('\t',1)
    if path.endswith(('.py','.json')) and (root/path).is_file():
        files[path]=info.split()[2]
selected=['simulation/rua_r05m/binding_identity.py']+['simulation/rua_r06m/'+name+'.py' for name in
    'axis_scope body_view clip_local_service clip_service_worker continuation cross_view local_bridge local_regions motion_context motion_read openarm_feed probability_regions reach_band relative_placement semantic_watch space visible_change watch_entry'.split()]
def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
for path in selected:
    files[path]=git('rev-parse',head+':'+path).decode().strip()
sources={}
for path,digest in files.items():
    b=(root/path).read_bytes()
    if blob(b)!=digest:
        # Exclude other modified modules entirely rather than fall back to local code.
        continue
    dst=stage/path
    dst.parent.mkdir(parents=True,exist_ok=True)
    dst.write_bytes(b)
    sources[path]=digest
assert set(selected)<=sources.keys()
(out/'sources.json').write_text(json.dumps(dict(common=base,monitor=head,selected=selected,staged=sources),indent=2))
sim=stage/'simulation'
run='46617b63b7ed49da89f14360ead15b63'
(sim/'runs').mkdir()
(sim/'runs'/run).symlink_to(root/'simulation/runs'/run)
test='simulation/rua_r06m/watch_entry_check.py'
(sim/'rua_r06m/watch_entry_check.py').write_bytes(git('show',head+':'+test))
# Child and worker resolve only projected code and installed libraries.
env=dict(os.environ,PYTHONPATH=os.pathsep.join(map(str,(sim,stage,stage/'src',stage/'integrations/codex_openarm_mcp/src'))))
code="""
import runpy,sys,json,os
from pathlib import Path
from rua_r06m.motion_read import Consumer
from rua_r06m import axis_scope,relative_placement
runpy.run_module('rua_r06m.watch_entry_check',run_name='__main__')
stage=Path.cwd().parent
paths=[Path(m.__file__).resolve() for m in tuple(sys.modules.values()) if getattr(m,'__file__',None)]
assert not any(str(p).startswith(str(Path.home()/'evorua-r06-observation')+'/') for p in paths)
(Path(os.environ['R04_OUTPUT'])/'imports.json').write_text(json.dumps(sorted(set(str(p.relative_to(stage)) for p in paths if p.is_relative_to(stage))),indent=2))
"""
subprocess.run([sys.executable,'-c',code,sys.argv[1]],env=env,cwd=sim,check=True)
