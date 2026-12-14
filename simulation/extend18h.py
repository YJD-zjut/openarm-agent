"""Post-hoc budget diagnostic only. Four new calls after HCR J snapshot."""
from recover18h import *
class Extra(Branch):
    def setup(self):
        cfg,api,task,n=super().setup()
        return cfg,api,task,n+4

k='J'
p=R/read(R/'HCR18f'/k/'run.json')['run']
g=R/read(R/'V18f'/k/'run.json')['run']
b=Extra('HX',k)
b.old=g
calls=read(p/'events.json')['calls']
c=next(x for x in calls if 'independent_visual_estimate' in x['result'])
b.turn=c['i'];b.review=c['result']['independent_visual_estimate']
b.contacts=[u['contact_m'] for u in c['result']['options']]
# original identity filename is only present on G; retain identical HCR mask reference
b.old=g
args={z['id']:json.loads(z['function']['arguments']) for m in read(g/'history.json') for z in m.get('tool_calls',[])}
b.before=[dict(args[x['id']],oid=x['result'].get('id')) for x in read(g/'events.json')['calls'] if x['i']<=b.turn and x['tool']=='locate_object']
(b.slot/'source.json').write_text(json.dumps(dict(run=p.name,forced=14,step=calls[-1]['result']['steps'])))
run(k,model=Prefix(p,13),experiment=b)
