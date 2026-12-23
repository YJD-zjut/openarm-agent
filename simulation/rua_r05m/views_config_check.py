"""Check only changed optional assembly declarations, no simulation or services."""
import json
import os
from pathlib import Path
from rua_r05m.body_geometry import BodyGeometryView
from rua_r05m.contact_feedback import ContactFeedback
from rua_r05m.guard_feedback import GuardFeedback
from rua_r05m.new_task import NewTask
from rua_r05m.views_trial import OptionalViews,ResearchViews
from rua_r05m.window_pixels import WindowReview


class Before(BodyGeometryView,NewTask):pass
class PriorCombined(WindowReview,BodyGeometryView,ContactFeedback,NewTask):pass


def main():
    comparisons={}
    for key in ('R05N01','R05N02'):
        a=PriorCombined(key,semantic_port=0);b=ResearchViews(key,semantic_port=0)
        assert a.setup()==b.setup()and a.system==b.system and a.sim_class==b.sim_class
        comparisons[key]='Pass-class extraction preserves all declarations, configuration and body'
    for condition in ('change','constant','other'):
        a=GuardFeedback(condition);b=OptionalViews(condition,semantic_port=0)
        old,new=a.setup(),b.setup()
        assert(old[0],old[2:],a.system,a.sim_class)==(new[0],new[2:],b.system,b.sim_class)
        tools={x['function']['name']:x for x in old[1]}
        extra={x['function']['name']:x for x in new[1]}
        assert len(extra)==len(new[1])
        assert set(extra)-set(tools)=={'body_geometry','segment_view','recorded_motion_hypotheses'}
        assert all(tools[n]==extra[n]for n in tools if n!='observation_window')
        assert new[3]is None
        comparisons[condition]=dict(original_task=old[2],config=old[0],old_tools=len(tools),new_tools=len(extra),
            unchanged_actions=True,unchanged_system=True,unchanged_budget=True)
    (Path(os.environ['R04_OUTPUT'])/'audit.json').write_text(json.dumps(dict(
        contributor='Monitor',comparisons=comparisons,model_calls=0,physical_integrations=0,
        scope='Explicit optional entry configuration only. Does not establish model choice or task effect.'),indent=2))
    print('two original natural tasks and three original optical conditions preserved;no model/physics')


if __name__=='__main__':main()
