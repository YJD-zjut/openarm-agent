"""Read-only archived OpenArm operation lookup audit, no model/physics imports."""
import ast,copy,hashlib,json,os
from pathlib import Path
from types import SimpleNamespace

def main(run):
    run=Path(run);ops=json.loads((run/'operations.json').read_text());src=Path(__file__).parents[1]/'agent.py'
    tree=ast.parse(src.read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='invoke');scope={}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'actual-agent-invoke','exec'),scope)
    def forbidden(*a,**k):raise AssertionError('unexpected dispatch')
    sim=SimpleNamespace(ops=copy.deepcopy(ops),dispatch=forbidden);before=copy.deepcopy(sim.ops);matches=[]
    for i,row in enumerate(ops,1):
        got=scope['invoke'](sim,'get_operation_status',{'operation_number':i});assert got==row
        assert got['operation_number']==i
        assert got['actual_before']['run_id']==run.name==got['actual_after']['run_id']
        matches.append(dict(operation_number=i,attempt_id=row['attempt_id'],status=row['status'],tool=row['tool'],partial=row.get('partial'),before_sim_s=row['actual_before']['sim_time'],after_sim_s=row['actual_after']['sim_time']))
    rejected=[]
    for i in [0,-1,len(ops)+1]:
        try:scope['invoke'](sim,'get_operation_status',{'operation_number':i})
        except ValueError:rejected.append(i)
        else:raise AssertionError('invalid operation accepted')
    assert sim.ops==before
    offered=[]
    for f in sorted(run.glob('*.request.json'),key=lambda p:int(p.name.split('.')[0])):
        q=json.loads(f.read_text());tool=next(t for t in q['tools'] if t['function']['name']=='get_operation_status')
        assert tool['function']['parameters']['required']==['operation_number'];offered.append(int(f.name.split('.')[0]))
    assert len(offered)==22
    out=dict(contributor='Monitor',run=run.name,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),operations_sha256=hashlib.sha256((run/'operations.json').read_bytes()).hexdigest(),matches=matches,rejected=rejected,actually_offered_turns=offered,record_unchanged=True,dispatch_calls=0,model_calls=0,physical_integrations=0,scope='Existing actual invoke branch and archived current operations; source AST isolated with dispatch forbidden. This is legal availability, not autonomous use or Panda last_receipt fix. Not malformed JSON/schema robustness certification.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
