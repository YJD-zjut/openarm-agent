"""Independent fixed pure alignment controls, no model/server/simulator."""
import copy,hashlib,itertools,json,os,subprocess
from pathlib import Path

def main(cache):
 ref='3295ca302738f24f9937cc17e552980a507a552d'
 def raw(path):return subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':simulation/'+path])
 source=raw('r01_template_order.py');scope={};exec(compile(source,'fixed-r01_template_order.py','exec'),scope);align=scope['align']
 tools=[dict(type='function',function=dict(name=n,description=n+' Unicode中文',parameters=dict(type='object',properties=dict(value=dict(type='number')),additionalProperties=False))) for n in ('one','two','three')]
 def render(ts,head='system',tail='user'):return head+'\n<tools>\n'+'\n'.join(json.dumps(t) for t in ts)+'\n</tools>\n'+tail
 wire=dict(model='qwen4',tools=copy.deepcopy(tools),messages=[dict(role='user',content='unchanged')],max_tokens=4096)
 original=copy.deepcopy(wire);positive=[]
 for order in itertools.permutations(range(3)):
  remote=render([tools[i] for i in order]);out=align(wire,render(tools),remote)
  assert out['tools']==[tools[i] for i in order] and dict(out,tools=wire['tools'])==wire
  assert wire==original and render(out['tools'])==remote
  positive.append(list(order))
 changed=copy.deepcopy(tools);changed[0]['function']['parameters']['properties']['value']['minimum']=0
 description=copy.deepcopy(tools);description[0]['function']['description']='altered'
 bad=[('schema',render(changed)),('description',render(description)),('head',render(tools,head='changed')),
      ('tail',render(tools,tail='changed')),('missing',render(tools[:2])),('duplicate',render(tools+tools[:1])),
      ('malformed','system\n<tools>\nnot-json\n</tools>\nuser'),('ambiguous',render(tools)+'\n<tools>\nx\n</tools>')]
 rejected=[]
 for label,remote in bad:
  try:align(wire,render(tools),remote)
  except ValueError:rejected.append(label)
  else:raise AssertionError(label)
 # Pure align binds names, not arbitrary original wire definitions. The caller's
 # exact second rendering is necessary; do not certify helper alone as contract.
 altered_wire=dict(wire,tools=changed);remote=render(tools[::-1]);out=align(altered_wire,render(tools),remote)
 assert render(out['tools'])!=remote
 caller=raw('r01_v2_count.py').decode();assert "if p!=actual or p!=post('/apply-template',w)['prompt']:" in caller
 ledger=list(map(json.loads,raw('rua_r05/results/S027/ledger.jsonl').decode().splitlines()))
 assert ledger[-1]['kind']=='end' and not ledger[-1]['unknown'] and not ledger[-1]['locked']
 assert not any(x['kind'] in ('dispatch','delivery','preflight') for x in ledger)
 out=dict(contributor='Monitor',peer_fixed=ref,alignment_source_sha256=hashlib.sha256(source).hexdigest(),count_source_sha256=hashlib.sha256(caller.encode()).hexdigest(),positive_permutations=positive,negative_rejected=rejected,original_wire_unchanged=True,helper_alone_does_not_verify_original_tool_definition=True,caller_exact_rerender_and_second_service_stability_check_statically_present=True,S027_ledger_events=len(ledger),S027_no_dispatch_delivery_or_preflight_in_provided_ledger=True,model_calls=0,physical_integrations=0,scope='Actual pure fixed helper with independent controls plus caller static checks/original nine-event ledger. No Basalt service call, tokenization reproduction, actual usage verification or physical scene recreation. Reconstructed D147 wires are not original unsaved S027 wire. Future same-service request usage and stability remain empirical; not autonomous recovery/success or learning eligibility.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('six permutations/eight independent negatives pass; exact caller rerender remains required, S027 predispatch scope retained')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
