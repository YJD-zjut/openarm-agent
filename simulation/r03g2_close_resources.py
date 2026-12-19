"""Closeout accounting from archived requests, responses and traces. No inference."""
from pathlib import Path
import json,re,hashlib
ROOT=Path('r03c_data')
def read(p):return json.loads(p.read_bytes())
def accounting():
 rows=[]
 for p in sorted(ROOT.glob('G2S*.json'),key=lambda p:int(re.search(r'\d+',p.stem).group())):
  if not re.fullmatch(r'G2S\d+',p.stem) or not 1<=int(p.stem[3:])<=44:continue
  tag=p.stem;old=read(p);d=ROOT/tag
  wires=[x for x in d.glob('*.wire.refs') if re.fullmatch(r'\d+\.wire.refs',x.name)]
  responses=[x for x in d.glob('*.response') if re.fullmatch(r'\d+\.response',x.name)]
  tokens=sum(read(x)['usage']['total_tokens'] for x in responses)
  steps=len((d/'evaluation/trace.jsonl').read_bytes().splitlines())
  assert (len(wires),len(responses),tokens,steps)==(old['wires'],old['requests'],old['tokens'],old['steps']),tag
  missing=sorted(int(x.name.split('.')[0]) for x in wires if not (d/(x.name.split('.')[0]+'.response')).exists())
  rows.append(dict(tag=tag,steps=steps,prepared_requests=len(wires),received_responses=len(responses),reported_tokens=tokens,missing_response_turns=missing,additional_consumption=None if missing else 0,file_span_s=old['file_span_s']))
 keys=('steps','prepared_requests','received_responses','reported_tokens','file_span_s')
 total={k:sum(x[k] for x in rows) for k in keys}
 s01=next(x for x in rows if x['tag']=='G2S01')
 assert (s01['steps'],s01['prepared_requests'],s01['received_responses'],s01['reported_tokens'])==(131,37,36,554746)
 old=read(ROOT/'G2-resources.json')
 assert total['steps']==old['totals']['steps'] and total['reported_tokens']==old['totals']['tokens']
 r=read(ROOT/'G2R01/recall.response');usage=r['usage']['total_tokens']
 assert usage==read(ROOT/'G2R01/audit.json')['tokens']
 incomplete=ROOT/'G2S39-incomplete'
 n=len((incomplete/'evaluation/trace.jsonl').read_bytes().splitlines())
 assert n==10
 extra=dict(G2S39=dict(steps=n,prepared_requests=0,received_responses=0,reported_tokens=0),G2R01=dict(steps=0,prepared_requests=1,received_responses=1,reported_tokens=usage))
 known={k:total[k]+sum(a[k] for a in extra.values()) for k in keys[:-1]}
 return dict(schema='G2 closeout accounting v2',corrects='G2-resources.json',original_sha256=hashlib.sha256((ROOT/'G2-resources.json').read_bytes()).hexdigest(),standard_archives=rows,standard_totals_including_S01=total,additional_known_records=extra,all_known_totals=known,unknown_or_unmeasured=['S01 request 37 has no response. Its generation and charged cost remain unknown; prepared wire is not proof of response or exact delivery.','Model startup, offline reviews and process overhead are outside summed file spans.','Incomplete39 has no reliable file-span scalar. No fabricated duration.'],cost_claim='Known lower bound only, not full lifecycle cost; S01 is included once.')
if __name__=='__main__':
 result=accounting();(ROOT/'G2-resources-v2.json').write_text(json.dumps(result,indent=2))
 print(result['standard_totals_including_S01']);print(result['all_known_totals'])
