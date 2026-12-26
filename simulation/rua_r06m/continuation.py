"""Optional simulation driver for successive user instructions on the same body.

No task text in this module. Terminal answers, switches and effects are distinct.
"""
import argparse
import json
from backend import put
from rua_r05m.session_binding import fingerprint
from pathlib import Path

from study import run
from rua_r05m.simple_framework import build_client
from .autonomous import PreviewRelocate
from .two_world import SeparatedWorld


class UserInstruction:
    def __init__(self, *, task, semantic_port, **extensions):
        super().__init__(semantic_port=semantic_port, **extensions)
        self.initial_user_task = task

    def setup(self):
        cfg, api, _, budget = super().setup()
        self.digest = fingerprint(cfg)
        return cfg, api, self.initial_user_task, budget

    def begin(self, sim, hist, events):
        hist = super().begin(sim, hist, events)
        path = sim.run/'registration.json'
        meta = json.loads(path.read_bytes())
        meta.update(config_sha=self.digest, config_hash_scope='actual setup, sorted compact JSON',
                    scoring='offline by instruction window, independent of final answer')
        put(path, meta)
        return hist


class Single(UserInstruction, PreviewRelocate):
    pass


class Pair(UserInstruction, SeparatedWorld):
    pass


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument('tag')
    p.add_argument('--vlm-port', type=int, required=True)
    p.add_argument('--semantic-port', type=int, required=True)
    p.add_argument('--deployment-file', required=True)
    p.add_argument('--request-journal', required=True)
    p.add_argument('--layout', choices=('single', 'pair'), required=True)
    p.add_argument('--task-file', type=Path, required=True)
    p.add_argument('--followup-task-file', type=Path, action='append', required=True)
    p.add_argument('--local-watch-port',type=int,help='Opt in to resident CPU semantic tools in this isolated job')
    p.add_argument('--motion-review',choices=('overlap','serial'),
                   help='Offer an explicit read-only visual opinion during a write; no automatic decision')
    a = p.parse_args(argv)
    if a.local_watch_port is not None and (not 1<=a.local_watch_port<=65535 or
            a.local_watch_port in (a.vlm_port,a.semantic_port)):
        p.error('a distinct loopback port is required for the local semantic service')
    tasks = [f.read_text(encoding='utf-8') for f in (a.task_file, *a.followup_task_file)]
    if not all(t.strip() for t in tasks):
        p.error('empty user instruction')
    client = build_client(a.tag, a.vlm_port, a.deployment_file, a.request_journal)
    policy = Pair if a.layout=='pair' else Single
    extras={}
    if a.motion_review:
        from .motion_review import MotionReview
        class Reviewed(MotionReview,policy):
            pass
        policy=Reviewed
        extras=dict(review_client=client,review_mode=a.motion_review)
    def execute(instance):
        return run(a.tag, model=client, effort='low', limit=None, followup_tasks=tasks[1:],
                   experiment=instance)
    if a.local_watch_port is None:
        return execute(policy(task=tasks[0], semantic_port=a.semantic_port,**extras))
    from .watch_entry import resident_policy
    with resident_policy(a.layout,a.tag,tasks[0],a.semantic_port,a.local_watch_port,**extras) as instance:
        return execute(instance)


if __name__=='__main__':
    print(main())
