"""Offline only. Bind measured first lift to its exact upstream native call."""
import sys,json,hashlib
from pathlib import Path
from a3split import split
def read(p):return json.loads(p.read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def link(p,calls):
    objects={}; options={}
    for c in calls:
        r=c['result'];i=c['i'];name=c['tool']
        if name=='execute_grasp_attempt' and 'after' in r and not c['schema']:return
        if not c['schema'] or name not in ('locate_object','prepare_grasp_preview','execute_grasp_attempt'):continue
        response=read(p/f'{i}.response.json')
        if 'choices' not in response:return
        msg=response['choices'][0]['message']
        fn=next(t['function'] for t in msg['tool_calls'] if t['id']==c['id'])
        assert fn['name']==name
        args=json.loads(fn['arguments'])
        if name=='execute_grasp_attempt':
            if 'after' in r:return options.get(args['preview_id'])
            continue
        if name=='locate_object':
            if 'id' not in r:continue
            loc=objects[r['id']]=i
        else:loc=objects.get(args['object_id'])
        for o in r.get('preview',r).get('options',[]):
            options[o['preview_id']]=(loc,[o['width_m']*1000,o['contact_m'][2]*1000])
def main(root,phase):
    sys.path.insert(0,str(Path.cwd()/'simulation'))
    from index20a2 import audit
    out=[]
    for k in split()[phase]:
        a=audit(Path(k+'.audit') if Path(k+'.audit').exists() else Path(k+'QA.audit'))
        assert a['key']==k and a['mode']=='QA'
        p=Path('simulation/runs')/a['run']
        assert read(p.parent/'QA18f'/k/'run.json')['run']==p.name
        assert read(p/'config.json')['fixture14'] in (2000+int(k[1:]),str(2000+int(k[1:])))
        assert digest(p.parent/'cross14'/str(2000+int(k[1:]))/'states.npy')==digest(Path(__file__).parent/'fixturesA3'/str(2000+int(k[1:]))/'states.npy')
        e=read(p/'events.json')
        post=[c['tool'] for c in e['calls'] if a['actions'] and c['i']>a['actions'][-1]['turn']]
        d=dict(key=k,run=p.name,trace=a['trace_sha'],strict=a['strict'],steps=a['steps'],termination=e['termination'],post=post,source=(root/'arm').read_text().strip(),split=phase,eligible=False)
        out.append(d)
        z=link(p,e['calls'])
        if not z or z[0] is None:continue
        i,geo=z
        import math
        bank=read(Path(__file__).parent/'scopeA3.json')
        d.update(geo=geo,alert=min(math.dist(geo,b[2]) for b in bank['reference'][k[0]])>bank['threshold_mm'][k[0]])
        g=a['actions'][0]
        assert g['tool']=='execute_grasp_attempt' and i<g['turn']
        req=p/f'{i}.request.json';res=p/f'{i}.response.json'
        r=read(res)
        target={'P':'chocolate_pudding_1','J':'orange_juice_1'}[k[0]]
        d.update(lift=g['eligible_lift'],held=g['held'],turn=i,request=digest(req),response=digest(res))
        d['eligible']=bool(phase=='collect' and d['source']=='collect' and g['eligible_lift'] and g['held']==[target] and r.get('model')=='Qwen3.5-4B' and r.get('stop')=='</tool_call>' and r['images'] and r['usage']['prompt_tokens']<=4096 and len(r['choices'][0]['message']['tool_calls'])==1)
    print(json.dumps(out,indent=2))
if __name__=='__main__':main(Path.cwd().parent,sys.argv[1])
