"""Verify physical preview lineage and context preservation after actors have exited."""
from pathlib import Path
import json,hashlib,sys
from harness01.context import compact

def load(p):return json.loads(p.read_text())
def lines(p):return list(map(json.loads,p.read_text().splitlines()))
def audit(arg):
    mode,k=arg.split('/')
    root=Path('runs')
    p=root/load(root/(mode+'18f')/k/'run.json')['run']
    events=load(p/'events.json')
    ledger=lines(p/(p.name+'.jsonl'))
    selected={};ids={};previews={};executed=[]
    sources=[]
    byid={v['id']:v for v in ledger}
    for r in ledger:
        kind=r['kind']
        if kind=='provider':
            assert r['schema']=='ha.2'
            assert r['source']['snapshot_id']==byid[r['observation']]['snapshot']
            sources.append([r['backend'],r['state'],len(r['regions'])])
            for a in r['regions']:
                assert a['id'] not in ids
                ids[a['id']]=r
        if kind=='selected':
            provider=ids[r['candidate']]
            assert r['observation']==provider['observation']
            for v in r['previews']:selected[v]=provider['backend']
        if kind=='receipt':
            z=r['result']
            src=byid[r['proposal']]
            if src['tool']=='locate_object':
                for a in z.get('preview',{}).get('options',[]):previews[a['preview_id']]='original'
            if src['tool']=='prepare_grasp_preview':
                for a in z.get('options',[]):previews[a['preview_id']]=selected.get(a['preview_id'],'original')
            if src['tool']=='execute_grasp_attempt' and 'before' in z:
                executed.append(previews[src['args']['preview_id']])
    if mode=='HP':
        print(json.dumps(dict(arg=arg,executed=executed,sources=sources)))
        return
    contexts=lines(p/'context.jsonl')
    assert len(contexts)==len(events['requests'])
    for i,c in enumerate(contexts):
        full=load(p/f'{i}.request.json')
        wire=(p/(c['wire']+'.wire')).read_bytes()
        assert hashlib.sha256(wire).hexdigest()==c['wire']
        assert json.loads(wire)==compact(full)
        assert c['prompt']==c['reported']==events['requests'][i]['usage']['prompt_tokens']
    usage=[v['usage'] for v in events['requests']]
    print(json.dumps(dict(arg=arg,executed=executed,sources=sources,extra_previews=len(selected),
        calls=sum(x['tool']=='inspect_regions' for x in events['calls']),
        input=sum(x['prompt_tokens'] for x in usage),cached=sum(x['prompt_tokens_details']['cached_tokens'] for x in usage),
        output=sum(x['completion_tokens'] for x in usage),preflight=sum(c['preflight_s'] for c in contexts))))
if __name__=='__main__':
    for arg in sys.argv[1:]:audit(arg)
