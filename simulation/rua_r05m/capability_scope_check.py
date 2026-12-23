"""Prepared-tool schema regression against actual immutable A14 model input."""
import copy,json,os
from pathlib import Path
from types import SimpleNamespace
from rua_r05m.self_view_trial import SelfViewTask

def main(root):
    root=Path(root);old=json.loads((root/'0.request.json').read_text())['tools'];task=SelfViewTask('R05N02',semantic_port=19146);cfg,new,_,budget=task.setup();assert budget is None
    assert json.loads((root/'operations.json').read_text())==[]
    new=task.tools_for(SimpleNamespace(ops=[]),new)
    assert len(old)==len(new) and [x['function']['name'] for x in old]==[x['function']['name'] for x in new]
    changed=[]
    for a,b in zip(old,new):
        if a==b:continue
        assert a['function']['name']=='prepare_grasp_preview'
        original=a['function']['description'];now=b['function']['description'];assert now.startswith(original) and '36–78mm' in now and '不是夹爪物理开口上下限' in now
        stripped=copy.deepcopy(b);stripped['function']['description']=original;assert stripped==a
        changed.append(dict(tool=a['function']['name'],before=original,after=now))
    assert len(changed)==1
    out=dict(contributor='Monitor',comparison_run=root.name,changes=changed,all_tool_names_and_parameter_schemas_preserved=True,config=cfg,model_calls=0,physical_integrations=0,scope='Only legacy composite compatibility description clarified; no tool permission, actuator bounds, phases, controller, collision or evaluator change. Not a new Agent result and does not fix prior A14 answer retroactively or supply actual jaw aperture/target geometry.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print('one compatibility description changed; actual registered API schemas preserved')
if __name__=='__main__':
    import sys
    main(sys.argv[1])
