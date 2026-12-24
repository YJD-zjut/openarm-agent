"""Use the frozen E01 rejected request and exactly the schema offered by the candidate."""
from pathlib import Path
import json,os,itertools,sys
from types import SimpleNamespace
from r04a_arguments import NotStarted
from jsonschema import Draft202012Validator
from rua_r06m.autonomous import PreviewRelocate

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/'evorua-r06-e01/simulation/runs/77ea525502994631803749194743acdb'
old=json.loads((root/'4.request.json').read_bytes())
call=old['messages'][-2]['tool_calls'][0]['function']
assert call['name']=='select_contact'
args=json.loads(call['arguments'])
assert json.loads(old['messages'][-1]['content'])['error']=='select_pixel_or_index'
policy=PreviewRelocate(semantic_port=19156)
sim=SimpleNamespace(ops=[object()])
api=policy.tools_for(sim,policy.setup()[1])
def contract(api):
    return next(t['function']['parameters'] for t in api if t['function']['name']=='select_contact')
schema=contract(api)
Draft202012Validator.check_schema(schema)
validate=Draft202012Validator(schema).is_valid
assert Draft202012Validator(contract(old['tools'])).is_valid(args) and not validate(args)
base={k:args[k] for k in ('snapshot_id','camera')}
optional=dict(pixel=[260,220],index=0,box=args['box'],center_base_m=[.32,-.12,.35])
result=[]
for bits in itertools.product((True,False),repeat=4):
    point,index,box,center=bits
    example={k:v for (k,v),enabled in zip(optional.items(),bits) if enabled}
    ok=validate(dict(base,**example))
    assert ok==((point and not index) or (index and not point and not center))
    rejection=None
    try:
        policy.validate_arguments(sim,'select_contact',dict(base,**example),api)
    except NotStarted as exc:
        rejection=exc.feedback
        assert rejection['dispatched'] is False
    assert (rejection is None)==ok
    result.append(dict(keys=list(example),allowed=ok,rejection=rejection))
Path(os.environ['R04_OUTPUT'],'cases.json').write_text(json.dumps(result,indent=2))
print('E01 box-only rejected; 16 combinations, accepted',sum(r['allowed'] for r in result))
