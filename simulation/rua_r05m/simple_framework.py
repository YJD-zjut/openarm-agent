"""One uncluttered OpenArm development fixture, original autonomous body interface."""
from copy import deepcopy

from rua_r05m.views_trial import ResearchViews, build_client
from rua_r04.live import Live


class SimpleFramework(ResearchViews):
    # The inherited Fixture callback addresses a second object's color at
    # 1.5/4 s even in its constant condition. This task has no such event.
    # Live supplies the same physical integrator/guards without that experiment.
    sim_class = Live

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


def main():
    import argparse
    from study import run
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('tag');p.add_argument('--vlm-port',type=int,required=True)
    p.add_argument('--semantic-port',type=int,required=True)
    p.add_argument('--deployment-file',required=True)
    p.add_argument('--request-journal',required=True)
    a=p.parse_args()
    if not all(1<=x<=65535 for x in (a.vlm_port,a.semantic_port)):p.error('invalid explicit service port')
    model=build_client(a.tag,a.vlm_port,a.deployment_file,a.request_journal)
    return run(a.tag,model=model,experiment=SimpleFramework(semantic_port=a.semantic_port),effort='low',limit=None)


if __name__=='__main__':print(main())
