import importlib.util,inspect,json
from pathlib import Path
from rua_r05m.views_trial import ResearchViews
spec=importlib.util.spec_from_file_location('h09','/tmp/r05-H09-review/simple_framework.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
a=ResearchViews('R05N01',semantic_port=19999);b=m.SimpleFramework(semantic_port=19999)
result={}
for k,policy in [('original',a),('candidate',b)]:
 sig=inspect.signature(policy.sim_class.preview)
 try:sig.bind(None,snapshot_id='snapshot',view='view',index=0,fit_wrist=True);status='accepted by signature'
 except TypeError as exc:status=str(exc)
 result[k]=dict(preview_signature=str(sig),explicit_fit_wrist=status)
assert result['original']['explicit_fit_wrist']=='accepted by signature'
assert 'unexpected keyword' in result['candidate']['explicit_fit_wrist']
Path('rua_r05/results/I01-H09/signature.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
