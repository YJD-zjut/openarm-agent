"""One uncluttered OpenArm development fixture, original autonomous body interface."""
from copy import deepcopy

from rua_r05m.views_trial import ResearchViews, build_client
from rua_r04.live import Live
from rua_r04b.visibility import ViewBody


class SimpleBody(ViewBody):
    """Keep all ViewBody abilities; omit only the unrelated Event color callback."""
    def _integrate(self):
        return Live._integrate(self)


class SimpleFramework(ResearchViews):
    # Event addresses a second object's color even in the constant condition.
    # Preserve ViewBody.preview(fit_wrist=...) rather than replacing the body.
    sim_class = SimpleBody

    def __init__(self, *, semantic_port):
        super().__init__('R05N01', semantic_port=semantic_port)

    def setup(self):
        cfg, api, prompt, budget = super().setup()
        cfg = deepcopy(cfg)
        # A NEW registered fixture, not a mutation or regrading of R05N01.
        # Keep the previously used development target, robot and static world;
        # remove only the irrelevant second loose object.
        cfg['objects'] = cfg['objects'][:1]
        cfg['shapes09'] = cfg['shapes09'][:1]
        cfg['case'] = 'R05F01-hold'
        return cfg, api, prompt, budget


class SimpleRelocate(SimpleFramework):
    """User-level intent only; position, tools and action granularity stay free."""
    def setup(self):
        cfg, api, _, budget = super().setup()
        cfg['case'] = 'R05F01-relocate'
        prompt = ('请用右臂把桌面上的蓝色方块挪到另一处空桌面上，'
                  '放稳、松开并撤开右手，确认实际结果。位置由你根据真实观测选择；'
                  '没有足够证据或不能合理继续时请说明不确定性并停止。')
        return cfg, api, prompt, budget


def main():
    import argparse
    from study import run
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('tag');p.add_argument('--vlm-port',type=int,required=True)
    p.add_argument('--semantic-port',type=int,required=True)
    p.add_argument('--deployment-file',required=True)
    p.add_argument('--request-journal',required=True)
    p.add_argument('--task',choices=('hold','relocate'),default='hold')
    p.add_argument("--snapshot-context", action="store_true", help="project consecutive same-clock snapshots on the wire only")
    a=p.parse_args()
    if not all(1<=x<=65535 for x in (a.vlm_port,a.semantic_port)):p.error('invalid explicit service port')
    model=build_client(a.tag,a.vlm_port,a.deployment_file,a.request_journal)
    policy = SimpleFramework if a.task=='hold' else SimpleRelocate
    instance=policy(semantic_port=a.semantic_port)
    instance.snapshot_context=a.snapshot_context
    return run(a.tag,model=model,experiment=instance,effort='low',limit=None)


if __name__=='__main__':print(main())
