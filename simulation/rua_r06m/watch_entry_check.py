"""Local-only entry test. No policy HTTP. Actual resident worker and frozen RGB-D for unary reads."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json,os,sys
from jsonschema import Draft202012Validator
from . import continuation
from .watch_entry import WatchSingle,WatchPair
from .semantic_watch import SemanticWatch

out=Path(os.environ['R04_OUTPUT'])
report=[]
def names(api):return {v['function']['name']:v for v in api}
for layout,old,new in [('single',continuation.Single,WatchSingle),('pair',continuation.Pair,WatchPair)]:
    common=dict(task='independent text',semantic_port=19152)
    a=old(**common);b=new(**common,predictor=None)
    cfg,api,task,budget=a.setup()
    cfg2,api2,task2,budget2=b.setup()
    assert (cfg,task,budget,a.writes,a.sim_class,a.system)==(cfg2,task2,budget2,b.writes,b.sim_class,b.system)
    assert len(cfg['objects'])==(1 if layout=='single' else 2)
    for count in (0,1,7):
        s=SimpleNamespace(ops=[None]*count)
        original=names(a.tools_for(s,api))
        new_api=b.tools_for(s,api2)
        exposed=names(new_api)
        assert len(exposed)==len(new_api) and all(exposed[k]==v for k,v in original.items())
        assert not (exposed.keys()-original.keys())&b.writes
        for tool in new_api:Draft202012Validator.check_schema(tool['function']['parameters'])
        report.append(dict(layout=layout,count=count,base=len(original),extended=len(exposed),
                           added=sorted(exposed.keys()-original.keys())))
print(report[0],report[-1],flush=True)
(out/'schemas.json').write_text(json.dumps(report,indent=2))

root0=Path('runs/46617b63b7ed49da89f14360ead15b63')
lines=(root0/'stream.jsonl').read_bytes().splitlines()[:2]
entries=list(map(json.loads,lines))
ref=entries[0]['reference']
root=out/root0.name
root.mkdir()
(root/'stream').symlink_to((root0/'stream').resolve())
(root/'stream.jsonl').write_bytes(b'\n'.join(lines)+b'\n')
s=SimpleNamespace(run=root,stream_dir=root/'stream',stream=SimpleNamespace(reference=ref),
    watch_views=['d415','d435'],subscriptions={ref:SimpleNamespace(log=entries,latest={e['camera']:e for e in entries})},
    d=SimpleNamespace(time=entries[0]['time_s']),snap=None)
tasks=[out/'first',out/'following']
for i,p in enumerate(tasks):p.write_text('developer input '+str(i))
args=[out.name,'--layout','pair','--task-file',str(tasks[0]),'--followup-task-file',str(tasks[1]),
      '--vlm-port','19151','--semantic-port','19152','--deployment-file','unused','--request-journal','unused']
def stub(tag,model,experiment,effort,limit,followup_tasks):
    assert tag==out.name and model=='fixture' and limit is None and followup_tasks==[tasks[1].read_text()]
    assert experiment.setup()[2]==tasks[0].read_text()
    if not isinstance(experiment,SemanticWatch):
        assert type(experiment)==continuation.Pair
        return 'default'
    assert type(experiment)==WatchPair
    def call(name,**args):
        r=experiment.call(s,name,args,{})
        assert not r.get('error'),r
        return r
    addr=dict(reference=ref,camera='d415',description='blue cube')
    a=call('watch_regions',**addr)
    reader=experiment.readers[a['watch_id']]
    for _ in range(3000):
        if reader.read()['cursor'] or reader.error:break
        reader.thread.join(.01)
    item,=call('read_region_watch',watch_id=a['watch_id'])['rows']
    call('end_region_watch',watch_id=a['watch_id'])
    one=call('segment_evidence',source_kind='recorded_view',revision=1,**addr)
    old=call('read_semantic_regions',query_id=item['query_id'])
    assert one['query_id']==item['query_id'] and old['result']['binding']==one['result']['binding']
    journal=list(map(json.loads,(root/'local-semantic-regions/queries.jsonl').read_bytes().splitlines()))
    ids=[j['backend']['client_request_id'] for j in journal]
    assert len(set(ids))==len(ids)==2
    (out/'result.json').write_text(json.dumps(dict(ids=ids,item=item,explicit=one),allow_nan=False))
    return 'extended'
with patch.object(continuation,'build_client',return_value='fixture'),patch.object(continuation,'run',stub):
    assert continuation.main(args)=='default'
    assert continuation.main(args+['--local-watch-port',sys.argv[1]])=='extended'
