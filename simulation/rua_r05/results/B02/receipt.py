"""Reconstruct the completed B183 native payload, template and output. No generation."""
from probe import originals,native,project
from pathlib import Path
from transformers import AutoProcessor
import json,sys,hashlib
root=Path(__file__).parent
d=json.loads((root/'request.json').read_bytes())
r=json.loads((root/'response.json').read_bytes())
a=originals(Path(sys.argv[1]))
original=json.loads(a['42.request.json'])
assert d==dict(original,messages=project(original['messages']))
proc=AutoProcessor.from_pretrained('../../../s9-local/4B',local_files_only=True)
x,t,n=native.inputs(proc,d)
assert t==r['template'] and n==r['images']==10 and x.input_ids.shape[1]==r['prompt_tokens']==36033
raw=proc.tokenizer.decode(r['token_ids'],skip_special_tokens=False,clean_up_tokenization_spaces=False)
assert raw==r['raw'] and raw.endswith(r['stop'])
assert native.parse_turn(raw,r['stop'],d['tools'])==r['message']
print('B183',n,r['prompt_tokens'],len(r['token_ids']),r['message']['tool_calls'])
print('same tool as last A17 reply',r['message']['tool_calls'][0]['function']==json.loads(a['41.response.json'])['choices'][0]['message']['tool_calls'][0]['function'])
