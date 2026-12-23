"""Independent fixed common-module import and original cancellation replay."""
import copy,hashlib,json,os,subprocess,sys
from pathlib import Path

def main(cache,cancel):
    out=Path(os.environ['R04_OUTPUT']);ref='419d73734435c96597bdec5f9ec896194b9bbd46';prefix='simulation/rua_r05/results/I00-H04/'
    def blob(p):return subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+p])
    manifest=json.loads(blob(prefix+'source-manifest.json'));overlay=out/'fixed';package=overlay/'rua_r05m';package.mkdir(parents=True);(package/'__init__.py').write_text('');proof=[]
    for row in manifest['closure']:
        raw=blob(row['path']);sha=hashlib.sha256(raw).hexdigest();expected=manifest['patched_session_sha'] if row['path'].endswith('session_binding.py') else row['sha256'];assert sha==expected
        dest=package/Path(row['path']).name;dest.write_bytes(raw);proof.append(dict(path=row['path'],sha256=sha))
    assert len(proof)==15
    env=dict(os.environ,PYTHONPATH=str(overlay)+os.pathsep+os.environ['PYTHONPATH'],PYTHONDONTWRITEBYTECODE='1')
    help_result=subprocess.run([sys.executable,'-m','rua_r05m.views_trial','--help'],env=env,text=True,capture_output=True,check=True);(out/'actual-help.log').write_text(help_result.stdout+help_result.stderr)
    code='''import sys,json,copy,hashlib
from pathlib import Path
from rua_r05m.views_trial import ResearchViews
from rua_r05m.session_binding import check_progress
import rua_r05m.session_binding as binding,rua_r05m.views_trial as views
root=Path(sys.argv[1]);overlay=Path(sys.argv[2]).resolve();manifest=json.loads(Path(sys.argv[3]).read_text())
for module in (binding,views):assert Path(module.__file__).resolve().is_relative_to(overlay)
a=ResearchViews('R05N02',semantic_port=19146).setup();assert a[3] is None
names=[t['function']['name'] for t in a[1]];assert {'body_geometry','segment_view','observation_window','recorded_motion_hypotheses'}<=set(names)
state=json.loads((root/'terminal.json').read_text());identity=json.loads((root/'accepted.json').read_text())['identity'];assert check_progress(state,identity)==state['progress'];rejected=[]
for field in identity:
 x=copy.deepcopy(state);v=x['cancelled']['identity'][field];x['cancelled']['identity'][field]=v+1 if type(v) is int else v+'foreign'
 try:check_progress(x,identity)
 except ValueError:rejected.append(field)
 else:raise AssertionError('foreign cancellation accepted')
for mode in ('missing','outer'):
 x=copy.deepcopy(state)
 if mode=='missing':del x['cancelled']['identity']
 else:x['cancelled']['request_id']='foreign'
 try:check_progress(x,identity)
 except ValueError:rejected.append(mode)
 else:raise AssertionError('incomplete cancellation accepted')
loaded=[]
for module in list(sys.modules.values()):
 path=getattr(module,'__file__',None)
 if path and Path(path).resolve().is_relative_to(overlay):loaded.append(str(Path(path).resolve().relative_to(overlay)))
print(json.dumps(dict(actual_entry_module=views.__file__,actual_consumer_module=binding.__file__,loaded_fixed_overlay=sorted(set(loaded)),tools=names,rejected=rejected,original_cancel_readable=True,model_calls=0,physical_integrations=0)))
'''
    (out/'source-manifest.json').write_text(json.dumps(manifest,indent=2));raw=subprocess.check_output([sys.executable,'-c',code,str(cancel),str(overlay),str(out/'source-manifest.json')],env=env,text=True);check=json.loads(raw);assert len(check['rejected'])==9
    audit=dict(contributor='Monitor',fixed_shared=ref,module_sources=proof,actual_import_check=check,model_calls=0,physical_integrations=0,scope='Fifteen actual fixed shared Git modules exact-checked, four new files plus patched consumer present in shared branch, imported in isolated overlay with original local non-rua_r05m dependencies. Actual CLI and setup/no-physics, original C26 cancellation and nine identity refusals verified independently. Not an entire shared checkout environment certification, native physical behavior, model selection, production adoption or cross-body policy transfer. H05 later compatibility-description patch not silently mixed into this fixed scope.')
    (out/'audit.json').write_text(json.dumps(audit,indent=2));print('fixed common15 module sources/import/setup/cancellation identity verified')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
