"""Re-use the archived worker input builder and parser with no network or inference."""
import ast,base64,copy,io,json,re,hashlib,subprocess
from types import SimpleNamespace as NS
import numpy as np
from model import WS,read
from deploy.monitor.open_worker import turn,PROFILE
from deploy.monitor.native_boolean import normalize
if not __debug__:raise RuntimeError('assertions needed')
source=subprocess.check_output(['git','show','07111e1:deploy/server/native21.py'])
assert hashlib.sha256(source).hexdigest()=='a7acc5c379a94d45cfd19d794d47aafebae2ab1b17d510d0c1d8caa2c75fc858'
scope=dict(base64=base64,copy=copy,io=io,json=json,re=re)
nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in ('inputs','parse','parse_turn')]
exec(compile(ast.Module(nodes,type_ignores=[]),'native21','exec'),scope)
parse=scope['parse']
scope['parse']=lambda text,tools:parse(normalize(text,tools),tools)
native=NS(inputs=scope['inputs'],parse_turn=scope['parse_turn'])


class Input(dict):
    def to(self,d):return self


class Replay:
    def __init__(self,response):
        self.r=response
        self.tokenizer=self

    def apply_chat_template(self,messages,**kw):
        assert kw['enable_thinking'] is False
        return self.r['template']

    def __call__(self,text,images,**kw):
        # Encoded lengths, token IDs and template are archived, not independently tokenized.
        assert len(images or [])==self.r['images']
        x=Input(image_grid_thw=[None]*self.r['images'],pixel_values=Input())
        x.input_ids=NS(shape=(1,self.r['usage']['prompt_tokens']))
        return x

    def generate(self,**kw):
        return np.array([[0]*self.r['usage']['prompt_tokens']+self.r['token_ids']])

    def decode(self,ids,skip_special_tokens,**kw):
        return self.r['raw' if skip_special_tokens else 'raw_with_special']


root=WS/'FM-01'
outcomes={}
for tag,row in read(root/'ledger.json').items():
    if tag[0] not in 'AH':continue
    p=root/'runs'/row['folder']
    for f in p.glob('*.request.json'):
        rfile=f.with_name(f.name.replace('request','response'))
        if not rfile.exists():status='missing_client_response'
        elif 'usage' not in (r:=read(rfile)):status='no_recorded_length'
        else:
            d=read(f)
            assert d.pop('max_tokens')==512
            proc=Replay(r)
            result=turn(dict(d,profile=PROFILE),int(f.name.split('.')[0]),native,proc,proc,
                        'cpu',None,{int(k):v for k,v in r['boundaries'].items()},16384)
            status=result.get('error','parsed')
            assert result['usage']==r['usage']
            if 'choices' in r:
                assert status=='parsed'
                def calls(x):return [c['function'] for c in x['choices'][0]['message'].get('tool_calls',[])]
                assert calls(result)==calls(r)
        outcomes[status]=outcomes.get(status,0)+1
print(sum(outcomes.values()),sorted(outcomes.items()))
