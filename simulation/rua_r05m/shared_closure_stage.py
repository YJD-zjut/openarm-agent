"""Prepare exact fixed-source overlay for actual imported dependency differences, no physics."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path

def main(cache,prior):
 out=Path(os.environ['R04_OUTPUT']);repo=Path(__file__).parents[2];target=out/'fixed';shutil.copytree(prior,target);ref='419d73734435c96597bdec5f9ec896194b9bbd46';env=dict(os.environ,PYTHONPATH=str(target)+os.pathsep+os.environ['PYTHONPATH'],PYTHONDONTWRITEBYTECODE='1')
 code='''import sys,json
from pathlib import Path
from rua_r05m.views_trial import ResearchViews
repo=Path(sys.argv[1]);print(json.dumps(sorted({str(Path(m.__file__).resolve().relative_to(repo)) for m in sys.modules.values() if getattr(m,'__file__',None) and Path(m.__file__).resolve().is_relative_to(repo) and Path(m.__file__).suffix=='.py'})))'''
 paths=json.loads(subprocess.check_output([sys.executable,'-c',code,str(repo)],env=env,text=True));lines=subprocess.check_output(['git','-C',cache,'ls-tree','-r',ref,'--',*paths],text=True);expected={x.split(chr(9),1)[1]:x.split()[2] for x in lines.splitlines()};differences=[]
 for name in paths:
  raw=(repo/name).read_bytes();oid=hashlib.sha1(b'blob '+str(len(raw)).encode()+bytes([0])+raw).hexdigest()
  if oid==expected.get(name):continue
  assert name.startswith('simulation/') and name.count('/')==1, 'needs explicit root-aware adaptation: '+name
  fixed=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+name]);assert hashlib.sha1(b'blob '+str(len(fixed)).encode()+bytes([0])+fixed).hexdigest()==expected[name]
  (target/Path(name).name).write_bytes(fixed);differences.append(dict(path=name,local_blob=oid,shared_blob=expected[name],shared_sha256=hashlib.sha256(fixed).hexdigest()))
 assert len(differences)==1 and differences[0]['path']=='simulation/r04a_arguments.py'
 # Future native validation can use this immutable overlay; no local production/source is changed.
 (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',fixed_shared=ref,actual_imported_local_files=len(paths),differences=differences,exact_overlay=str(target),model_calls=0,physical_integrations=0,scope='Static actual-import closure adjustment only; copies fixed shared r04a_arguments into a new isolated overlay, never reverts the Monitor fix in source. Missing field-alias deepcopy must be independently reported, not hidden by hybrid imports. Full native check follows separately.'),indent=2));print('one actual dependency difference isolated without changing either research branch')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
