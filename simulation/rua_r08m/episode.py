"""Isolated two-object OpenArm study, with no action or goal logic in the body."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path

from rua_r05m.session_binding import fingerprint
from rua_r06m.continuation import Pair, build_client, run

HERE = Path(__file__).resolve().parent


class Layout(Pair):
    def setup(self):
        cfg, api, task, limit = super().setup()
        # Isolated scene fixture. Do not use the positions in any policy or controller.
        cfg.update(case="R08-separated-rectangle",
                   objects=[[-.009, -.127, -.16, "yellow"], [.069, .044, .10, "blue"]],
                   shapes09=[["box", [.078, .049, .052]], ["box", [.05] * 3]])
        self.digest = fingerprint(cfg)
        return cfg, api, task, limit


def inspect_policy(policy, body=Pair.sim_class):
    cfg, tools, task, limit = policy.setup()
    baseline = Pair(task=task, semantic_port=0)
    old_cfg, old_tools, old_task, old_limit = baseline.setup()
    assert old_tools == tools and old_limit is limit is None
    assert task == old_task and policy.system == baseline.system
    assert policy.open_cognition and policy.sim_class is body
    assert policy.snapshot_context == baseline.snapshot_context
    assert policy.writes == baseline.writes
    assert policy.digest == fingerprint(cfg)
    assert {k for k in cfg if cfg[k] != old_cfg[k]} == {'objects','shapes09','case'}
    mods = {str(inspect.getsourcefile(c)) for c in type(policy).mro()[:-1]}
    report = dict(config=cfg, task=task, tool_count=len(tools),
                  tools=[t['function']['name'] for t in tools],
                  digest=policy.digest, schema=fingerprint(tools),
                  writes=sorted(policy.writes),
                  body=[cls.__name__ for cls in body.mro()],
                  modules={str(Path(f).relative_to(HERE.parent)):
                           hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in mods})
    print(json.dumps(report, ensure_ascii=False))


def main(factory=Layout, *, argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument('tag')
    p.add_argument('--check', action='store_true')
    p.add_argument('--vlm-port', type=int)
    p.add_argument('--semantic-port', type=int)
    p.add_argument('--deployment-file')
    p.add_argument('--request-journal')
    a = p.parse_args(argv)
    policy = factory(task=(HERE / 'relocate.txt').read_text().strip(), semantic_port=a.semantic_port or 0)
    if a.check:
        return inspect_policy(policy, factory.sim_class)
    if not (a.deployment_file and a.request_journal and a.vlm_port and a.semantic_port):
        p.error('registered deployment, ports, journal required')
    client = build_client(a.tag, a.vlm_port, a.deployment_file, a.request_journal)
    print(run(a.tag, model=client, effort='low', limit=None, experiment=policy,
              followup_tasks=[(HERE / 'next.txt').read_text().strip()]))


if __name__ == '__main__':
    main()
