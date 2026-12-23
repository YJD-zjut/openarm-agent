"""Actual shared tools_for vs existing leaf-detachment fix; no robot instantiated."""
import ast,copy,hashlib,json,os,subprocess
from pathlib import Path
from types import SimpleNamespace
from rua_r05m.views_trial import ResearchViews
from r04a_arguments import ArgumentFeedback as Local

def main(cache):
 raw=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show','419d737:simulation/r04a_arguments.py']);ns={'__name__':'fixed_argument_module'};exec(compile(raw,'fixed-shared-r04a_arguments','exec'),ns);Common=ns['ArgumentFeedback']
 task=ResearchViews('R05N02',semantic_port=19146);cfg,api,_,_=task.setup();original=copy.deepcopy(api)
 baseline=Common.tools_for(task,SimpleNamespace(ops=[]),api);candidate=Local.tools_for(task,SimpleNamespace(ops=[]),api);assert api==original
 def flatten(x,path=''):
  out={}
  if isinstance(x,dict):
   for k,v in x.items():out.update(flatten(v,path+'/'+str(k)))
  elif isinstance(x,list):
   for i,v in enumerate(x):out.update(flatten(v,path+'/'+str(i)))
  else:out[path]=x
  return out
 a=flatten(baseline);b=flatten(candidate);difference=[dict(path=k,shared=a.get(k),detached=b.get(k)) for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)]
 assert difference and all(x['path'].endswith('/description') for x in difference)
 for row in difference:assert row['shared']=='Latest completed/returned operation number; a rejected request does not increment it.' and '/after_operation/' not in row['path']
 # A minimal valid schema demonstrates why container deepcopy by itself does not split shared leaves.
 leaf={'type':'integer'};tiny=[{'function':{'name':'write','parameters':{'properties':{'after_operation':leaf},'required':[]}}},{'function':{'name':'read','parameters':{'properties':{'index':leaf},'required':[]}}}];fake=SimpleNamespace(writes={'write'})
 x=Common.tools_for(fake,SimpleNamespace(ops=[]),tiny);y=Local.tools_for(fake,SimpleNamespace(ops=[]),tiny);assert 'description' in x[1]['function']['parameters']['properties']['index'] and 'description' not in y[1]['function']['parameters']['properties']['index']
 out=dict(contributor='Monitor',fixed_shared='419d73734435c96597bdec5f9ec896194b9bbd46',shared_source_sha256=hashlib.sha256(raw).hexdigest(),existing_fix='f90cb34',actual_tools_changed_descriptions=difference,minimal_alias_counterexample=True,input_schema_unchanged=True,numeric_constraints_unchanged=True,model_calls=0,physical_integrations=0,scope='Current common tools_for mutates unrelated aliased integer leaf descriptions within its returned deep copy; no input mutation or numeric permission change. Existing local detach fix prevents it. Does not prove this text caused any historical model decision or physical failure. Integrate existing fix rather than recreate a controller or authorization rule.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('actual shared API alias-description propagation independently reproduced; existing fix preserved')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
