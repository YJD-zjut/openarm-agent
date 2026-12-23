"""Independent static/diagnostic-artifact scope check, not original S023 validation."""
import ast,collections,hashlib,json,os,subprocess
from pathlib import Path

def main(cache):
    ref='67f97e1c';prefix='simulation/rua_r05/results/D136/';files={n:subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+prefix+n]) for n in ('replay.py','replay.json')}
    tree=ast.parse(files['replay.py']);contexts=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='SimpleNamespace'];assert len(contexts)==2
    session=next(n for n in contexts if any(k.arg=='window46' for k in n.keywords));assert 'supports_world_delta' not in [k.arg for k in session.keywords] and next(k.value.value for k in session.keywords if k.arg=='window46') is True
    point_source=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':simulation/r01_a11.py']);assert b'getattr(s, "supports_world_delta", False) is True' in point_source
    results=json.loads(files['replay.json']);assert len(results)==2 and results[0]['candidate'] is False and results[1]['candidate'] is True
    assert results[0]['reads']==[] and results[0]['result']['error']=='ValueError: GeneratorExp'
    reads=results[1]['reads'];assert len(reads)==30
    descriptions=collections.Counter(x['types']['world_delta_m'] for x in reads);assert descriptions=={'world vector m; no direct move mode':30}
    assert {x['state_id'] for x in reads}=={'47eaf2d4ddcf4327a79a49fb36c40df610'}
    audit=dict(contributor='Monitor',peer_fixed=ref,source_sha256={n:hashlib.sha256(raw).hexdigest() for n,raw in files.items()},declared_old_subreads=0,declared_candidate_subreads=30,diagnostic_context_omits_capability_flag=True,legacy_world_delta_description_count=30,actual_program_wire_response_npz_supplied=False,model_calls=0,physical_integrations=0,scope='Source and Scientist-produced diagnostic JSON only. Exact fallback type wording differs from an explicitly WorldDelta-enabled session; no evidence numeric coordinates differ or program branches on wording. Actual original55.wire/response and22.npz/preflight absent, so source identity, original19 refusals and original program result remain unverified. Static code/time matching alone not RGB provenance or unique snapshot proof. This limits metadata fidelity; it does not invalidate all numeric results or imply actual S023 runtime changed.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(audit,indent=2));print('D136 diagnostic metadata fallback and missing original provenance explicitly identified')

if __name__=='__main__':
    import sys
    main(sys.argv[1])
