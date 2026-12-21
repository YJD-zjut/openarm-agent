"""Monitor-side original native wire + multi-call preflight. No physical handler."""
import ast
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from deploy.monitor.native_boolean import normalize
from rua_r04.thinking import parse, parse_answer

src=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources'
peer=src/'c38bbb7'
for f,h in [('simulation/r04a_arguments.py','c45004db197c2fedecaf25ea8a475452230c810aafd38664089fffda7bf403a1'),
            ('simulation/study.py','f32e495e209ca35bad1fdaa1079bdb62a2631672f241bd762b7ea9a4e3b47e32'),
            ('deploy/monitor/native_feedback.py','df64ae188fdb748ea60dd31add2b4d1dc2ff810804c42707f9503025ccecda62')]:
    assert sha256((peer/f).read_bytes()).hexdigest()==h
sys.path[:0]=[str(peer/'simulation'),str(peer/'deploy/monitor')]
from native_feedback import parse_for_feedback
from r04a_arguments import ArgumentFeedback
import study
assert Path(study.__file__)==peer/'simulation/study.py'

source=(src/'native21.py').read_bytes()
assert sha256(source).hexdigest()=='a7acc5c379a94d45cfd19d794d47aafebae2ab1b17d510d0c1d8caa2c75fc858'
ns=dict(json=json,re=re)
nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in ('parse','parse_turn')]
exec(compile(ast.Module(nodes,type_ignores=[]),'native21','exec'),ns)
original=ns['parse']
ns['parse']=lambda text,tools:parse_for_feedback(original,normalize(text,tools),tools)
native=SimpleNamespace(parse_turn=ns['parse_turn'])
out=Path(os.environ['R04_OUTPUT'])
class Stub:
    def __init__(self,cfg):
        self.run=out/cfg['case']
        self.run.mkdir()
        self.ops=[None]*cfg['previous']
        self.locked=False
        self.d=SimpleNamespace(time=0.)
    def close(self):pass

class Policy(ArgumentFeedback):
    sim_class=Stub
    writes={'execute_robot_action','execute_grasp_attempt','place_on_support','execute_pose'}
    open_cognition=True
    profile='never-post'
    def setup(self):return dict(case=label,previous=previous),deepcopy(api),'synthetic',None
    def begin(self,s,h,e):self.s=s;return h
    def failure(self,r):return None
    def unknown(self,r):return r.get('execution_unknown',False)
    def call(self,s,n,a,ev):
        s.ops.append(deepcopy(a))
        if label=='unknown':raise RuntimeError('synthetic post-entry loss')
        return dict(status='completed',operation_number=len(s.ops))

def run(messages):
    policy=Policy()
    it=iter(messages+[None])
    def model(wire):
        content=next(it)
        if content is None:
            msg=dict(role='assistant',content='stop')
        else:
            msg=parse(content,'<|im_end|>',wire['tools'],native) if '</think>' in content else parse_answer(content,wire['tools'],native)
            for j,c in enumerate(msg['tool_calls']):c['id']=f'{len(wire["messages"])}-{j}'
        return dict(choices=[dict(message=msg,finish_reason='tool_calls' if msg.get('tool_calls') else 'stop')])
    folder=study.run('r04a-peer',model=model,limit=None,experiment=policy)
    ev=json.loads((folder/'events.json').read_bytes())
    results=[c['result'] for c in ev['calls']]
    print(label,'handlers',len(policy.s.ops)-previous,'termination',ev['termination'],[r.get('status') for r in results])
    return results,policy.s.ops[previous:],ev['termination']

for label,rid,k,previous in [('A09','81f3777d83b945babc364a2019c9937f',32,5),('A10','7ee4b9750fba438387e2794f0a409b93',19,2),('A13','168aa7c041f7440788ffc62d3cc7aa45',4,1)]:
    p=Path('runs')/rid
    api=json.loads((p/f'{k}.request.json').read_bytes())['tools']
    raw=json.loads((p/f'{k}.response.json').read_bytes())['raw_with_special']
    assert raw.endswith('<|im_end|>')
    results,ops,end=run([raw.removesuffix('<|im_end|>')])
    assert end=='stop' and not ops and len(results)==1
    assert results[0]['status']=='not_started' and results[0]['dispatched'] is False
    assert {'A09':'concrete_blockers','A10':'contact_ref','A13':'after_operation'}[label] in str(results[0]['issues'])

missing=raw.split('</think>')[-1].removesuffix('<|im_end|>').strip()
def corrected(n):
    return missing.replace('</function>',f'<parameter=after_operation>\n{n}\n</parameter>\n</function>')
label='correct'
results,ops,end=run([missing,corrected(1)])
assert len(ops)==1 and ops[0]['after_operation']==1 and end=='stop'
label='unknown'
results,ops,end=run([corrected(1)+corrected(2)])
assert end=='execution_unknown' and len(ops)==len(results)==1
label='multi'
results,ops,end=run(['<think>'+corrected(1)+'</think>'+missing+corrected(1)+corrected(1)])
assert len(ops)==1 and [r['status'] for r in results]==['not_started','completed','not_started']
label='future'
results,ops,end=run([corrected(1)+corrected(2)])
print('same generated turn; observed predecessor count 1; operations accepted by preflight',len(ops))
for bad in ('<tool_response>'+corrected(1),corrected(1)+'</tool_call>',corrected(1)+'<|im_start|>user'):
    try:parse_answer(bad,api,native)
    except ValueError:continue
    raise AssertionError('bad boundary')
