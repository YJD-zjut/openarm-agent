"""Pure task/schema differential; does not start a robot, camera or service."""
import hashlib,json,os
from pathlib import Path
from rua_r05m.self_view_trial import SelfViewTask,TASK
from rua_r05m.views_trial import ResearchViews

def main():
    parent=ResearchViews('R05N02',semantic_port=19146);new=SelfViewTask('R05N02',semantic_port=19146);a=parent.setup();b=new.setup()
    assert a[0]==b[0] and a[1]==b[1] and a[3] is b[3] is None and a[2]!=b[2]==TASK
    assert parent.system==new.system and new.open_cognition and new.writes==parent.writes
    names=[x['function']['name'] for x in b[1]];assert len(names)==len(set(names))
    assert {'body_geometry','get_robot_state','get_robot_snapshot','segment_view','execute_robot_action','observation_window'}<=set(names)
    out=dict(contributor='Monitor',pure_setup_only=True,fixture_control_tools_schema_system_budget_unchanged=True,task=TASK,tools=names,config=b[0],model_calls=0,physical_integrations=0,scope='Only task text changed from original R05N02. This check is not perception, motion or autonomous success. No live services started; no new decision budget, task stage, forced tool or target answer.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print('unchanged fixture/API/protection and voluntary natural task contract verified')
if __name__=='__main__':main()
